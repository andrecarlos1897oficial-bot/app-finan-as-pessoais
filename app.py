"""Minhas Finanças - controle financeiro pessoal com Flask.

Onde fica cada coisa:
    app.py         rotas (as páginas do site)
    db.py          tudo que fala com o banco SQLite
    utils.py       validação, formatação e contas
    categorias.py  listas de categorias e os módulos do hexágono

Para rodar: python app.py  ->  http://127.0.0.1:5001
"""

import hashlib
import hmac
import os
import re
import secrets
import time
from datetime import datetime, timedelta
from decimal import Decimal

from flask import (
    Flask, abort, flash, redirect, render_template,
    request, session, url_for,
)

import db as banco
import db_firebase
import demo
from cotacoes import montar_carteira
from metas import mensal_para, montar_metas
from orcamento import calcular, categoria_do_orcamento, montar_orcamentos
from categorias import (
    CATEGORIAS_DESPESA, CATEGORIAS_INVESTIMENTO, CATEGORIAS_ORCAMENTO,
    CATEGORIAS_RECEITA, MODULOS, TIPOS_META,
)
from utils import (
    FUSO_BRASILIA, ErroValidacao, agora, escolher_categoria, formatar_brl, formatar_data,
    formatar_decimal, limpar_texto, montar_barras, parse_quantidade, parse_valor,
    somar,
)

# ---------------------------------------------------------------------------
# Configuração
# ---------------------------------------------------------------------------

# A pasta "instance" guarda o banco e a chave secreta.
# Na Vercel só é permitido gravar em /tmp.
if os.environ.get("VERCEL"):
    PASTA_DADOS = "/tmp/instance"
else:
    PASTA_DADOS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "instance")
os.makedirs(PASTA_DADOS, exist_ok=True)


def carregar_secret_key():
    """Usa a chave do ambiente ou a do arquivo. Se não existir, cria uma."""
    chave = os.environ.get("FINANCAS_SECRET_KEY")
    if chave:
        return chave

    caminho = os.path.join(PASTA_DADOS, "secret_key.txt")
    if os.path.exists(caminho):
        with open(caminho, encoding="utf-8") as arquivo:
            chave = arquivo.read().strip()
        if chave:
            return chave

    chave = secrets.token_hex(32)
    with open(caminho, "w", encoding="utf-8") as arquivo:
        arquivo.write(chave)
    return chave


app = Flask(__name__)
app.config["SECRET_KEY"] = carregar_secret_key()
app.config["DATABASE"] = os.environ.get(
    "FINANCAS_DB", os.path.join(PASTA_DADOS, "financas.sqlite")
)
# Banco permanente: ligado quando existe a chave do Firebase
app.config["FIREBASE"] = os.environ.get("FIREBASE_CREDENTIALS", "")
# Os testes desligam isto para não acessar a internet
app.config["COTACOES"] = True
app.config["APAGAR_APOS_PRAZO"] = True  # os testes com datas antigas desligam
app.config["SESSION_COOKIE_HTTPONLY"] = True
app.config["SESSION_COOKIE_SAMESITE"] = "Lax"
app.config["PERMANENT_SESSION_LIFETIME"] = timedelta(hours=24)  # vida do cookie
app.config["MAX_CONTENT_LENGTH"] = 64 * 1024  # formulários de até 64 KB
# Na internet a senha é obrigatória; no computador ela é opcional.
app.config["NA_INTERNET"] = bool(os.environ.get("VERCEL"))
app.config["SENHA"] = os.environ.get("FINANCAS_SENHA", "")
app.config["CHAVE_DO_AMBIENTE"] = os.environ.get("FINANCAS_SECRET_KEY", "")

app.config["SESSION_COOKIE_SECURE"] = False
if os.environ.get("VERCEL"):
    app.config["SESSION_COOKIE_SECURE"] = True  # cookie só por HTTPS
else:
    # No computador, só responde a estes endereços. Sem isso, um site malicioso
    # poderia apontar o próprio domínio para 127.0.0.1 e ler seus dados.
    extras = os.environ.get("FINANCAS_HOSTS", "")
    app.config["TRUSTED_HOSTS"] = ["127.0.0.1", "localhost"] + extras.split()

banco.init_app(app)
with app.app_context():
    banco.init_db()


# ---------------------------------------------------------------------------
# Funções que rodam em todas as páginas
# ---------------------------------------------------------------------------

TAMANHO_MINIMO_DA_SENHA = 12
TAMANHO_MINIMO_DA_CHAVE = 32


def problema_de_configuracao():
    """Devolve o motivo para o app não abrir, ou None se está tudo certo."""
    senha = app.config["SENHA"]
    chave_do_banco = app.config["FIREBASE"]
    if chave_do_banco and not db_firebase.ler_credenciais(chave_do_banco):
        return "App bloqueado: FIREBASE_CREDENTIALS não é uma chave JSON válida."
    if not senha and app.config["NA_INTERNET"]:
        return "App bloqueado: crie a variável FINANCAS_SENHA no servidor."
    if senha and len(senha) < TAMANHO_MINIMO_DA_SENHA:
        return (f"App bloqueado: FINANCAS_SENHA precisa ter pelo menos "
                f"{TAMANHO_MINIMO_DA_SENHA} caracteres.")
    # Sem uma chave fixa, cada servidor criaria a sua e o login falharia
    if app.config["NA_INTERNET"] and len(app.config["CHAVE_DO_AMBIENTE"]) < TAMANHO_MINIMO_DA_CHAVE:
        return (f"App bloqueado: crie a variável FINANCAS_SECRET_KEY com pelo menos "
                f"{TAMANHO_MINIMO_DA_CHAVE} caracteres.")
    return None


@app.before_request
def bloquear_se_desprotegido():
    """Sem senha e chave seguras, nenhuma página ou dado é entregue."""
    problema = problema_de_configuracao()
    if problema and request.endpoint != "static":
        return problema, 503, {"Content-Type": "text/plain; charset=utf-8"}
    return None


@app.before_request
def conferir_csrf():
    """Só aceita formulários enviados pelo próprio site (proteção CSRF)."""
    if "csrf_token" not in session:
        session["csrf_token"] = secrets.token_urlsafe(32)

    if request.method == "POST":
        enviado = request.form.get("csrf_token", "")
        if not secrets.compare_digest(enviado.encode(), session["csrf_token"].encode()):
            abort(400, description="Sessão expirada ou formulário inválido. Recarregue a página.")


# ---------- Login ----------

TENTATIVAS = {}  # endereço de quem tentou -> horários dos erros
MAXIMO_DE_ERROS = 5
TEMPO_DE_BLOQUEIO = 5 * 60  # segundos
DURACAO_DO_LOGIN = 12 * 60 * 60  # segundos, contados desde a entrada


def marca_da_senha():
    """Resumo da senha atual. Se ela mudar, os logins antigos deixam de valer."""
    chave = app.config["SECRET_KEY"].encode()
    return hmac.new(chave, app.config["SENHA"].encode(), hashlib.sha256).hexdigest()


def esta_logado():
    """O prazo conta da entrada e não se renova, mesmo com o app em uso."""
    if session.get("login") != marca_da_senha():
        return False
    return time.time() - session.get("entrou_em", 0) < DURACAO_DO_LOGIN


# Únicas páginas abertas sem login e sem estar em teste
ROTAS_PUBLICAS = ("entrar", "iniciar_teste", "limpar_testes", "static")
# O que o visitante em teste pode usar. O que não está aqui é negado.
ROTAS_DO_TESTE = (
    "dashboard", "relatorios", "extratos", "adicionar", "nova_receita", "nova_despesa",
    "novo_investimento", "nova_meta", "novo_orcamento", "configuracoes",
    "alternar_tema", "logout", "editar", "excluir",
    "definir_limite", "remover_limite",
    "guardar_na_meta", "concluir_meta",
)


def em_teste():
    """Visitante com um espaço de teste que ainda existe e não venceu."""
    demo_id = session.get("demo")
    return bool(demo_id) and not demo.vencido(demo_id) and banco.existe_demo(demo_id)


@app.before_request
def exigir_login():
    """Com FINANCAS_SENHA definida, só entra quem tem a senha ou está em teste."""
    # Endereço recusado (TRUSTED_HOSTS): deixa o Flask responder com o erro 400
    if getattr(request.routing_exception, "code", None) == 400:
        return None
    if not app.config["SENHA"]:
        # Sem senha não há modo de teste: um cookie antigo de teste é descartado
        session.pop("demo", None)
        return None
    if request.endpoint in ROTAS_PUBLICAS:
        return None
    if esta_logado():
        return None
    if em_teste():
        if request.endpoint in ROTAS_DO_TESTE or request.endpoint is None:
            return None
        flash("Essa área não está disponível no modo de teste.", "erro")
        return redirect(url_for("dashboard"))
    session.pop("demo", None)
    return redirect(url_for("entrar"))


# ---------- Prazo dos lançamentos ----------

HORAS_ATE_APAGAR = 24  # vale para todos: dono e visitantes


def apagar_lancamentos_vencidos():
    limite = agora() - timedelta(hours=HORAS_ATE_APAGAR)
    banco.apagar_vencidos(limite.strftime("%Y-%m-%d %H:%M:%S"))


@app.before_request
def aplicar_prazo():
    """Apaga o que venceu antes de qualquer tela mostrar os dados.

    Fica depois de exigir_login: só roda para quem pode ver as páginas.
    """
    if app.config["APAGAR_APOS_PRAZO"] and request.endpoint not in ROTAS_PUBLICAS + (None,):
        apagar_lancamentos_vencidos()


def endereco_do_visitante():
    """Na Vercel o endereço vem no cabeçalho X-Real-IP."""
    if os.environ.get("VERCEL"):
        return request.headers.get("X-Real-IP", request.remote_addr)
    return request.remote_addr


@app.route("/entrar", methods=["GET", "POST"])
def entrar():
    if not app.config["SENHA"] or esta_logado():
        return redirect(url_for("dashboard"))

    if request.method == "POST":
        quem = endereco_do_visitante()
        limite = time.time() - TEMPO_DE_BLOQUEIO
        erros = [hora for hora in TENTATIVAS.get(quem, []) if hora > limite]

        if len(erros) >= MAXIMO_DE_ERROS:
            flash("Muitas tentativas. Espere 5 minutos.", "erro")
        elif secrets.compare_digest(
                request.form.get("senha", "").encode(), app.config["SENHA"].encode()):
            TENTATIVAS.pop(quem, None)
            return abrir_sessao()
        else:
            # Apaga os erros vencidos, para a lista não crescer sem parar
            for endereco in list(TENTATIVAS):
                if TENTATIVAS[endereco][-1] <= limite:
                    del TENTATIVAS[endereco]
            TENTATIVAS[quem] = erros + [time.time()]
            flash("Senha incorreta.", "erro")

    return render_template("entrar.html", tela="entrar")


def abrir_sessao():
    """Começa uma sessão nova depois que a pessoa digitou a senha certa."""
    session.clear()
    session.permanent = True
    session["login"] = marca_da_senha()
    session["entrou_em"] = time.time()
    return redirect(url_for("dashboard"))


# ---------- Modo de teste ----------

TESTES_CRIADOS = {}  # endereço -> horários em que começou um teste
ULTIMA_LIMPEZA = {"hora": 0}
INTERVALO_DA_LIMPEZA = 10 * 60  # segundos


def limpar_demos():
    """Apaga os testes vencidos. No máximo uma vez a cada 10 minutos."""
    if time.time() - ULTIMA_LIMPEZA["hora"] < INTERVALO_DA_LIMPEZA:
        return
    ULTIMA_LIMPEZA["hora"] = time.time()
    for demo_id in banco.listar_demos():
        if demo.vencido(demo_id):
            banco.apagar_demo(demo_id)


@app.route("/demo", methods=["POST"])
def iniciar_teste():
    if not app.config["SENHA"] or esta_logado():
        return redirect(url_for("dashboard"))
    limpar_demos()

    quem = endereco_do_visitante()
    uma_hora_atras = time.time() - 60 * 60
    for endereco in list(TESTES_CRIADOS):
        if TESTES_CRIADOS[endereco][-1] <= uma_hora_atras:
            del TESTES_CRIADOS[endereco]
    recentes = [h for h in TESTES_CRIADOS.get(quem, []) if h > uma_hora_atras]
    ativos = [i for i in banco.listar_demos() if not demo.vencido(i)]

    if len(recentes) >= demo.MAXIMO_POR_ENDERECO or len(ativos) >= demo.MAXIMO_DE_VISITANTES:
        flash("Muitos testes abertos agora. Tente mais tarde.", "erro")
        return redirect(url_for("entrar"))

    TESTES_CRIADOS[quem] = recentes + [time.time()]
    demo_id = demo.novo_id()
    banco.criar_demo(demo_id)
    session.clear()
    session.permanent = True
    session["demo"] = demo_id
    return redirect(url_for("dashboard"))


@app.route("/limpar-demo")
def limpar_testes():
    """Chamada uma vez por dia pela Vercel. Só apaga o que já venceu."""
    limpar_demos()
    if app.config["APAGAR_APOS_PRAZO"]:
        apagar_lancamentos_vencidos()
    return "ok", 200, {"Content-Type": "text/plain; charset=utf-8"}


# ---------- Preferências ----------
# Ficam em cookies no navegador. Assim não se perdem quando o servidor da
# internet troca de máquina e apaga o banco temporário.

PREFERENCIAS = {"tema": "escuro", "moeda": "BRL", "notificacoes": "sim",
                "perfil_nome": "", "perfil_email": ""}


def ler_preferencia(nome):
    valor = request.cookies.get(nome, PREFERENCIAS[nome])
    if nome == "tema" and valor != "claro":
        return "escuro"
    return valor[:120]


def salvar_preferencias(resposta, **valores):
    for nome, valor in valores.items():
        resposta.set_cookie(
            nome, valor, max_age=365 * 24 * 60 * 60, httponly=True, samesite="Lax",
            secure=app.config["SESSION_COOKIE_SECURE"],
        )
    return resposta


@app.context_processor
def variaveis_dos_templates():
    """Variáveis que todos os arquivos HTML podem usar."""
    return {
        "app_nome": "Minhas Finanças",
        "csrf_token": session.get("csrf_token", ""),
        "data_hora": agora().strftime("%d/%m/%Y %H:%M"),
        "tema_atual": ler_preferencia("tema"),
        "modo_teste": bool(session.get("demo")),
    }


@app.after_request
def cabecalhos_de_seguranca(resposta):
    """Diz ao navegador o que a página pode ou não carregar."""
    resposta.headers["Content-Security-Policy"] = (
        "default-src 'self'; script-src 'self'; "
        "style-src 'self' 'unsafe-inline'; "
        "img-src 'self' data:; font-src 'self'; connect-src 'self'; "
        "base-uri 'none'; form-action 'self'; "
        "frame-ancestors 'self' http://127.0.0.1:* http://localhost:* https://*.vercel.app"
    )
    resposta.headers["X-Content-Type-Options"] = "nosniff"
    # Páginas com dados financeiros não ficam guardadas no navegador
    if request.endpoint != "static":
        resposta.headers["Cache-Control"] = "no-store"
    resposta.headers["Referrer-Policy"] = "no-referrer"
    resposta.headers["Permissions-Policy"] = (
        "geolocation=(), microphone=(), camera=(), payment=()"
    )
    return resposta


# ---------------------------------------------------------------------------
# Funções de apoio das rotas
# ---------------------------------------------------------------------------

def ler_periodo():
    """Lê ?periodo= do endereço e devolve o período, o filtro e o texto da tela."""
    hoje = agora()
    if request.args.get("periodo") == "anual":
        return "anual", hoje.strftime("%Y"), hoje.strftime("%Y")
    return "mensal", hoje.strftime("%Y-%m"), hoje.strftime("%m/%Y")


def valores_do_formulario(modulo, registro):
    """O que está salvo, no formato brasileiro, para preencher um formulário."""
    valores = dict(registro)
    campo = modulo["campo_valor"]
    valores[campo] = formatar_decimal(valores[campo])
    if valores.get("mensal"):
        valores["mensal"] = formatar_decimal(valores["mensal"])
    if "quantidade" in valores:
        valores["quantidade"] = valores["quantidade"] or ""
    return valores


def montar_itens(modulo, linhas):
    """Prepara os registros de um módulo para aparecerem na lista da tela."""
    itens = []
    for linha in linhas:
        subtitulo = ""
        if modulo["campo_subtitulo"]:
            subtitulo = linha[modulo["campo_subtitulo"]]
        itens.append({
            "id": linha["id"],
            "tipo": modulo["tipo"],
            "modulo": modulo["id"],
            "etiqueta": modulo["etiqueta"],
            "titulo": linha[modulo["campo_titulo"]],
            "subtitulo": subtitulo,
            "valor": formatar_brl(linha[modulo["campo_valor"]]),
            "data": formatar_data(linha["criado_em"]),
            "criado_em": linha["criado_em"],  # usado só para ordenar
            # usados pelo formulário da janela flutuante
            "campo_valor": modulo["campo_valor"],
            "valores": valores_do_formulario(modulo, linha),
            "listas": FORMULARIOS[modulo["tabela"]][2],
        })
    return itens


def montar_grafico(modulo, linhas):
    """Soma por categoria (nas metas, por tipo) para desenhar as barras."""
    campo = "tipo" if modulo["id"] == "metas" else "categoria"
    somas = {}
    for linha in linhas:
        somas[linha[campo]] = somas.get(linha[campo], 0) + Decimal(linha[modulo["campo_valor"]])
    maiores = sorted(somas.items(), key=lambda par: par[1], reverse=True)[:7]
    return [{
        "rotulo": nome,
        "valor": formatar_brl(soma),
        "altura": max(8, int(soma * 100 / maiores[0][1])),  # a maior barra vale 100%
    } for nome, soma in maiores]


def montar_estatisticas(modulo, linhas):
    """Quantidade, média e maior valor do período."""
    valores = [Decimal(linha[modulo["campo_valor"]]) for linha in linhas]
    return {
        "quantidade": len(valores),
        "media": formatar_brl(sum(valores) / len(valores) if valores else 0),
        "maior": formatar_brl(max(valores, default=0)),
    }


def montar_resumo(filtro):
    """Busca os cinco módulos no banco e calcula totais, saldo e movimentos."""
    totais = {}
    quantidades = {}
    movimentos = []
    for modulo in MODULOS:
        linhas = banco.listar(modulo["tabela"], filtro)
        totais[modulo["id"]] = somar(linhas, modulo["campo_valor"])
        quantidades[modulo["id"]] = len(linhas)
        movimentos += montar_itens(modulo, linhas)

    movimentos.sort(key=lambda item: item["criado_em"], reverse=True)
    saldo = totais["entradas"] - totais["saidas"]
    return {
        "totais": totais,
        "quantidades": quantidades,
        "movimentos": movimentos,
        "saldo": formatar_brl(saldo),
        "saldo_positivo": saldo >= 0,
        "barras": montar_barras(totais["entradas"], totais["saidas"]),
    }


# Filtros usados nos arquivos HTML: {{ valor|brl }} e {{ instante|hora }}
app.add_template_filter(formatar_brl, "brl")
app.add_template_filter(formatar_decimal, "decimal")
app.add_template_filter(lambda texto: formatar_data(texto)[:5], "data_curta")  # só dia/mês


@app.template_filter("hora")
def formatar_hora(instante):
    return datetime.fromtimestamp(instante, FUSO_BRASILIA).strftime("%d/%m %H:%M")


def texto_quantidade(quantidade):
    return "1 lançamento" if quantidade == 1 else f"{quantidade} lançamentos"


# ---------------------------------------------------------------------------
# Painel e extratos
# ---------------------------------------------------------------------------

@app.route("/")
def dashboard():
    periodo, filtro, texto_periodo = ler_periodo()
    resumo = montar_resumo(filtro)

    # As seis pétalas do hexágono: os cinco módulos e os relatórios
    petalas = []
    for modulo in MODULOS:
        petalas.append({
            "id": modulo["id"],
            "tipo": modulo["tipo"],
            "numero": modulo["numero"],
            "titulo": modulo["titulo"],
            "total": formatar_brl(resumo["totais"][modulo["id"]]),
            "quantidade": texto_quantidade(resumo["quantidades"][modulo["id"]]),
        })
    petalas.append({
        "id": "relatorios",
        "tipo": "relatorios",
        "numero": "06",
        "titulo": "Relatórios",
        "total": f"{len(resumo['movimentos'])} reg.",
        "quantidade": "Resumo e exportação",
    })

    return render_template(
        "dashboard.html", tela="resumo",
        periodo=periodo, texto_periodo=texto_periodo,
        petalas=petalas, resumo=resumo,
    )


@app.route("/extratos/relatorios")
def relatorios():
    periodo, filtro, texto_periodo = ler_periodo()
    resumo = montar_resumo(filtro)

    cartoes = []
    for modulo in MODULOS:
        cartoes.append({
            "id": modulo["id"],
            "tipo": modulo["tipo"],
            "titulo": modulo["titulo"],
            "total": formatar_brl(resumo["totais"][modulo["id"]]),
        })

    return render_template(
        "extrato_relatorios.html", tela="extrato",
        periodo=periodo, texto_periodo=texto_periodo,
        cartoes=cartoes, resumo=resumo,
    )


def buscar_modulo(tipo):
    """Módulo pelo nome que aparece no endereço. Responde 404 se não existir."""
    for modulo in MODULOS:
        if modulo["tipo"] == tipo:
            return modulo
    abort(404)


@app.route("/extratos/<tipo>")
def extratos(tipo):
    """Lista completa de um módulo. Ex.: /extratos/receitas"""
    modulo = buscar_modulo(tipo)
    periodo, filtro, texto_periodo = ler_periodo()
    # "Tudo" mostra também o que foi lançado em anos anteriores
    if request.args.get("periodo") == "todos":
        periodo, filtro, texto_periodo = "todos", None, "todo o período"
    linhas = banco.listar(modulo["tabela"], filtro)

    # A carteira usa todos os aportes, não só os do período escolhido
    carteira = None
    if modulo["id"] == "investimentos" and app.config["COTACOES"]:
        carteira = montar_carteira(banco.listar("investimentos"))

    # O orçamento é sempre do mês: compara limites, despesas e receitas
    painel = None
    if modulo["id"] == "orcamentos":
        mes = agora().strftime("%Y-%m")
        periodo, texto_periodo = "mensal", agora().strftime("%m/%Y")
        linhas = banco.listar("orcamentos")  # a lista para editar mostra todos
        painel = montar_orcamentos(
            banco.listar("orcamentos", mes), banco.listar("despesas", mes),
            banco.listar("receitas", mes), CATEGORIAS_ORCAMENTO)

    # Metas: mostra todas, com tudo o que já foi guardado em cada uma
    painel_metas = None
    if modulo["id"] == "metas":
        periodo = "todos"
        linhas = banco.listar("metas")
        painel_metas = montar_metas(linhas, banco.listar("aportes"), agora().date())

    return render_template(
        "extrato_base.html", tela="extrato",
        painel_metas=painel_metas,
        painel=painel,
        categorias_de_orcamento=CATEGORIAS_ORCAMENTO,
        periodo=periodo, texto_periodo=texto_periodo,
        modulo=modulo,
        carteira=carteira,
        itens=montar_itens(modulo, linhas),
        total=formatar_brl(somar(linhas, modulo["campo_valor"])),
        grafico=montar_grafico(modulo, linhas),
        estatisticas=montar_estatisticas(modulo, linhas),
    )


# ---------------------------------------------------------------------------
# Formulários de lançamento
# Todos seguem os mesmos passos: validar, salvar, avisar e recarregar.
# ---------------------------------------------------------------------------

@app.route("/adicionar")
def adicionar():
    return render_template("adicionar.html", tela="adicionar")


# Cada função lê e valida um formulário. Servem para criar e para editar.

def ler_receita():
    return {
        "valor": str(parse_valor(request.form.get("valor"))),
        "categoria": escolher_categoria(request.form.get("categoria"), CATEGORIAS_RECEITA),
    }


def ler_despesa():
    return {
        "valor": str(parse_valor(request.form.get("valor"))),
        "categoria": escolher_categoria(request.form.get("categoria"), CATEGORIAS_DESPESA),
    }


def ler_investimento():
    return {
        "valor": str(parse_valor(request.form.get("valor"))),
        "categoria": escolher_categoria(
            request.form.get("categoria"), CATEGORIAS_INVESTIMENTO),
        "ativo": limpar_texto(
            request.form.get("ativo"), "o nome do ativo", maximo=80, obrigatorio=False),
        "quantidade": parse_quantidade(request.form.get("quantidade")),
    }


def ler_mensal(valor_total):
    """O plano é opcional: valor por mês, ou em quantos meses chegar lá."""
    meses = request.form.get("meses", "").strip()
    if meses:
        if not re.fullmatch(r"[1-9][0-9]{0,2}", meses):
            raise ErroValidacao("Informe a quantidade de meses, de 1 a 999.")
        return str(mensal_para(valor_total, int(meses)))
    texto = request.form.get("mensal", "").strip()
    return str(parse_valor(texto)) if texto else ""


def ler_meta():
    dados = {
        "nome": limpar_texto(request.form.get("nome"), "o nome da meta"),
        "valor_total": str(parse_valor(request.form.get("valor_total"))),
        "tipo": escolher_categoria(request.form.get("tipo"), TIPOS_META, "um tipo"),
    }
    # Só o formulário de criação tem o plano. Ao editar, o que está salvo fica.
    if "mensal" in request.form or "meses" in request.form:
        dados["mensal"] = ler_mensal(parse_valor(request.form.get("valor_total")))
    return dados


def avisar_orcamento(categoria_da_despesa):
    """Depois de uma despesa, avisa se o limite do mês está perto ou estourou."""
    categoria = categoria_do_orcamento(categoria_da_despesa)
    mes = agora().strftime("%Y-%m")
    limite = sum(
        (Decimal(l["valor"]) for l in banco.listar("orcamentos", mes)
         if l["categoria"] == categoria), Decimal("0"))
    if not limite:
        return

    gasto = sum(
        (Decimal(l["valor"]) for l in banco.listar("despesas", mes)
         if categoria_do_orcamento(l["categoria"]) == categoria), Decimal("0"))
    conta = calcular(limite, gasto)
    if conta["situacao"] == "estourado":
        flash(f"O orçamento de {categoria} estourou em {formatar_brl(conta['excesso'])}.", "erro")
    elif conta["situacao"] == "atencao":
        flash(f"Atenção: você já usou {conta['usado']}% do orçamento de {categoria}.", "erro")


def ler_orcamento():
    return {
        "nome": limpar_texto(request.form.get("nome"), "o nome do orçamento"),
        "valor": str(parse_valor(request.form.get("valor"))),
        "categoria": escolher_categoria(request.form.get("categoria"), CATEGORIAS_ORCAMENTO),
    }


@app.route("/receitas/nova", methods=["GET", "POST"])
def nova_receita():
    if request.method == "POST":
        try:
            dados = ler_receita()
            dados["criado_em"] = banco.agora_iso()
            banco.inserir("receitas", dados)
            flash(f"Receita de {formatar_brl(dados['valor'])} salva em {dados['categoria']}.", "sucesso")
            return redirect(url_for("nova_receita"))
        except ErroValidacao as erro:
            flash(str(erro), "erro")

    return render_template("receitas_nova.html", tela="adicionar", categorias=CATEGORIAS_RECEITA)


@app.route("/despesas/nova", methods=["GET", "POST"])
def nova_despesa():
    if request.method == "POST":
        try:
            dados = ler_despesa()
            dados["criado_em"] = banco.agora_iso()
            banco.inserir("despesas", dados)
            flash(f"Despesa de {formatar_brl(dados['valor'])} salva em {dados['categoria']}.", "sucesso")
            avisar_orcamento(dados["categoria"])
            if request.args.get("origem") == "orcamentos":
                return redirect(url_for("extratos", tipo="orcamentos"))
            return redirect(url_for("nova_despesa"))
        except ErroValidacao as erro:
            flash(str(erro), "erro")
            if request.args.get("origem") == "orcamentos":
                return redirect(url_for("extratos", tipo="orcamentos"))

    return render_template("despesas_nova.html", tela="adicionar", categorias=CATEGORIAS_DESPESA,
                           valores=request.form if request.method == "POST" else request.args)


@app.route("/investimentos/novo", methods=["GET", "POST"])
def novo_investimento():
    if request.method == "POST":
        try:
            dados = ler_investimento()
            dados["criado_em"] = banco.agora_iso()
            banco.inserir("investimentos", dados)
            flash(f"Aporte de {formatar_brl(dados['valor'])} confirmado em {dados['categoria']}.", "sucesso")
            return redirect(url_for("novo_investimento"))
        except ErroValidacao as erro:
            flash(str(erro), "erro")

    return render_template("investimentos_novo.html", tela="adicionar", categorias=CATEGORIAS_INVESTIMENTO)


@app.route("/metas/nova", methods=["GET", "POST"])
def nova_meta():
    if request.method == "POST":
        try:
            dados = ler_meta()
            dados["criado_em"] = banco.agora_iso()
            banco.inserir("metas", dados)
            flash(f'Meta "{dados["nome"]}" criada com objetivo de {formatar_brl(dados["valor_total"])}.', "sucesso")
            return redirect(url_for("nova_meta"))
        except ErroValidacao as erro:
            flash(str(erro), "erro")

    return render_template("metas_nova.html", tela="adicionar", tipos=TIPOS_META)


@app.route("/orcamentos/novo", methods=["GET", "POST"])
def novo_orcamento():
    if request.method == "POST":
        try:
            dados = ler_orcamento()
            dados["criado_em"] = banco.agora_iso()
            banco.inserir("orcamentos", dados)
            flash(f'Orçamento "{dados["nome"]}" de {formatar_brl(dados["valor"])} confirmado.', "sucesso")
            return redirect(url_for("novo_orcamento"))
        except ErroValidacao as erro:
            flash(str(erro), "erro")

    return render_template("orcamentos_novo.html", tela="adicionar", categorias=CATEGORIAS_ORCAMENTO,
                           valores=request.form if request.method == "POST" else request.args)


# ---------- Limites direto na tela de orçamentos ----------

def limites_do_mes(categoria):
    mes = agora().strftime("%Y-%m")
    return [l for l in banco.listar("orcamentos", mes) if l["categoria"] == categoria]


@app.route("/orcamentos/limite", methods=["POST"])
def definir_limite():
    """Cria ou troca o limite de uma categoria no mês."""
    try:
        categoria = escolher_categoria(request.form.get("categoria"), CATEGORIAS_ORCAMENTO)
        valor = str(parse_valor(request.form.get("valor")))
        atuais = limites_do_mes(categoria)
        if atuais:
            # Fica um só registro com o novo valor
            banco.atualizar("orcamentos", str(atuais[0]["id"]), {"valor": valor})
            for sobra in atuais[1:]:
                banco.excluir("orcamentos", str(sobra["id"]))
        else:
            banco.inserir("orcamentos", {
                "nome": categoria, "valor": valor, "categoria": categoria,
                "criado_em": banco.agora_iso()})
        flash(f"Limite de {categoria}: {formatar_brl(valor)}.", "sucesso")
    except ErroValidacao as erro:
        flash(str(erro), "erro")
    return redirect(url_for("extratos", tipo="orcamentos"))


@app.route("/orcamentos/limite/remover", methods=["POST"])
def remover_limite():
    categoria = request.form.get("categoria", "")
    for linha in limites_do_mes(categoria):
        banco.excluir("orcamentos", str(linha["id"]))
    flash("Limite removido.", "sucesso")
    return redirect(url_for("extratos", tipo="orcamentos"))


# ---------- Metas: guardar dinheiro ----------

@app.route("/metas/<meta_id>/aporte", methods=["POST"])
def guardar_na_meta(meta_id):
    meta = buscar_registro("metas", meta_id)[1]
    try:
        valor = str(parse_valor(request.form.get("valor")))
        banco.inserir("aportes", {
            "meta_id": meta_id, "valor": valor, "criado_em": banco.agora_iso()})
        flash(f'{formatar_brl(valor)} aplicados em "{meta["nome"]}".', "sucesso")
        cartao = montar_metas([meta], banco.listar("aportes"), agora().date())["cartoes"][0]
        if not cartao["falta"]:
            flash(f'Parabéns! Você bateu a meta "{meta["nome"]}".', "sucesso")
    except ErroValidacao as erro:
        flash(str(erro), "erro")
    return redirect(url_for("extratos", tipo="metas"))


@app.route("/metas/<meta_id>/concluir", methods=["POST"])
def concluir_meta(meta_id):
    """Leva uma meta batida para a área de metas concluídas."""
    meta = buscar_registro("metas", meta_id)[1]
    cartao = montar_metas([meta], banco.listar("aportes"), agora().date())
    if cartao["falta"]:
        flash("Essa meta ainda não foi alcançada.", "erro")
    else:
        banco.atualizar("metas", meta_id, {"concluida": agora().strftime("%Y-%m-%d")})
        flash(f'"{meta["nome"]}" foi para as metas concluídas.', "sucesso")
    return redirect(url_for("extratos", tipo="metas"))


# ---------------------------------------------------------------------------
# Editar e excluir um lançamento
# ---------------------------------------------------------------------------

# tabela -> (função que valida, arquivo do formulário, listas que ele usa)
FORMULARIOS = {
    "receitas": (ler_receita, "receitas_nova.html", {"categorias": CATEGORIAS_RECEITA}),
    "despesas": (ler_despesa, "despesas_nova.html", {"categorias": CATEGORIAS_DESPESA}),
    "investimentos": (ler_investimento, "investimentos_novo.html",
                      {"categorias": CATEGORIAS_INVESTIMENTO}),
    "metas": (ler_meta, "metas_nova.html", {"tipos": TIPOS_META}),
    "orcamentos": (ler_orcamento, "orcamentos_novo.html",
                   {"categorias": CATEGORIAS_ORCAMENTO}),
}

# Número (SQLite) ou código de letras e números (Firestore)
FORMATO_DO_ID = re.compile(r"[A-Za-z0-9]{1,40}")


def pagina_de_volta(tipo):
    """Volta para a lista de onde a pessoa veio: a categoria ou os Relatórios."""
    periodo = request.args.get("periodo")
    if request.args.get("origem") == "relatorios":
        return url_for("relatorios", periodo=periodo)
    if request.args.get("origem") == "orcamentos":
        return url_for("extratos", tipo="orcamentos")
    return url_for("extratos", tipo=tipo, periodo=periodo)


def buscar_registro(tipo, registro_id):
    """Devolve o módulo e o registro. Responde 404 se algum não existir."""
    modulo = buscar_modulo(tipo)
    registro = None
    if FORMATO_DO_ID.fullmatch(registro_id):
        registro = banco.obter(modulo["tabela"], registro_id)
    if registro is None:
        abort(404)
    return modulo, registro


@app.route("/extratos/<tipo>/<registro_id>/editar", methods=["GET", "POST"])
def editar(tipo, registro_id):
    modulo, registro = buscar_registro(tipo, registro_id)
    leitor, arquivo, listas = FORMULARIOS[modulo["tabela"]]
    voltar = pagina_de_volta(tipo)

    if request.method == "POST":
        try:
            banco.atualizar(modulo["tabela"], registro_id, leitor())
            flash("Alterações salvas.", "sucesso")
            return redirect(voltar)
        except ErroValidacao as erro:
            flash(str(erro), "erro")
        valores = request.form
    else:
        valores = valores_do_formulario(modulo, registro)

    return render_template(
        arquivo, tela="extrato", valores=valores, voltar=voltar,
        acao=url_for("editar", tipo=tipo, registro_id=registro_id,
                     periodo=request.args.get("periodo")),
        **listas,
    )


@app.route("/extratos/<tipo>/<registro_id>/excluir", methods=["GET", "POST"])
def excluir(tipo, registro_id):
    """O GET só pergunta. Apagar exige o POST com o token do formulário."""
    modulo, registro = buscar_registro(tipo, registro_id)
    voltar = pagina_de_volta(tipo)

    if request.method == "POST":
        banco.excluir(modulo["tabela"], registro_id)
        flash("Lançamento excluído.", "sucesso")
        return redirect(voltar)

    return render_template(
        "excluir.html", tela="extrato", modulo=modulo, voltar=voltar,
        item=montar_itens(modulo, [registro])[0],
        acao=url_for("excluir", tipo=tipo, registro_id=registro_id,
                     periodo=request.args.get("periodo")),
    )


# ---------------------------------------------------------------------------
# Perfil e configurações
# ---------------------------------------------------------------------------

@app.route("/perfil", methods=["GET", "POST"])
def perfil():
    if request.method == "POST":
        try:
            nome = limpar_texto(request.form.get("nome"), "seu nome")
            email = limpar_texto(request.form.get("email"), "seu e-mail", maximo=120)
            if not re.match(r"^[^@\s]+@[^@\s]+\.[^@\s]+$", email):
                raise ErroValidacao("Informe um e-mail válido.")
            flash("Perfil atualizado.", "sucesso")
            return salvar_preferencias(
                redirect(url_for("perfil")), perfil_nome=nome, perfil_email=email)
        except ErroValidacao as erro:
            flash(str(erro), "erro")

    return render_template(
        "perfil.html", tela="perfil",
        nome=ler_preferencia("perfil_nome"), email=ler_preferencia("perfil_email"),
        tem_senha=bool(app.config["SENHA"]),
    )


@app.route("/seguranca")
def seguranca():
    return render_template(
        "seguranca.html", tela="perfil",
        tem_senha=bool(app.config["SENHA"]),
        chave_fixa=bool(os.environ.get("FINANCAS_SECRET_KEY")),
        banco_permanente=bool(app.config["FIREBASE"]),
    )


@app.route("/perfil/logout", methods=["POST"])
def logout():
    demo_id = session.get("demo")
    if demo_id:
        # Sair do teste apaga os dados na hora
        banco.fechar_db()
        banco.apagar_demo(demo_id)
    session.clear()
    flash("Você saiu da conta.", "sucesso")
    return redirect(url_for("entrar" if app.config["SENHA"] else "perfil"))


@app.route("/configuracoes", methods=["GET", "POST"])
def configuracoes():
    if request.method == "POST":
        tema = request.form.get("tema", "escuro")
        moeda = request.form.get("moeda", "BRL")
        notificacoes = "sim" if request.form.get("notificacoes") == "sim" else "nao"

        if tema not in ("claro", "escuro"):
            flash("Tema inválido.", "erro")
        elif moeda != "BRL":
            flash("Somente BRL (R$) está disponível nesta versão.", "erro")
        else:
            flash("Configurações salvas.", "sucesso")
            return salvar_preferencias(
                redirect(url_for("configuracoes")),
                tema=tema, moeda=moeda, notificacoes=notificacoes)

    return render_template(
        "configuracoes.html", tela="configuracoes",
        tema=ler_preferencia("tema"),
        moeda=ler_preferencia("moeda"),
        notificacoes=ler_preferencia("notificacoes"),
    )


@app.route("/tema/alternar", methods=["POST"])
def alternar_tema():
    """Troca entre claro e escuro e volta para a página em que a pessoa estava."""
    novo_tema = "claro" if ler_preferencia("tema") == "escuro" else "escuro"

    # Só volta para endereços do próprio site ("//outro.com" seria de fora).
    # A lista de caracteres barra TAB, quebra de linha e "\", que o navegador
    # ignora ou troca e poderiam levar para outro site.
    destino = request.form.get("next", "")
    if not re.fullmatch(r"/(?!/)[A-Za-z0-9_./?=&%-]*", destino):
        destino = url_for("dashboard")
    return salvar_preferencias(redirect(destino), tema=novo_tema)


# ---------------------------------------------------------------------------
# Páginas de erro
# ---------------------------------------------------------------------------

@app.errorhandler(400)
def erro_400(erro):
    # Host recusado: não dá para montar a página HTML, então responde só texto
    if app.config.get("TRUSTED_HOSTS") and request.url_rule is None and request.routing_exception:
        return "Requisição recusada.", 400, {"Content-Type": "text/plain; charset=utf-8"}
    return render_template("erro.html", tela="", codigo=400, mensagem=erro.description), 400


@app.errorhandler(404)
def erro_404(_erro):
    return render_template("erro.html", tela="", codigo=404, mensagem="Página não encontrada."), 404


if __name__ == "__main__":
    app.run(
        host="127.0.0.1",
        port=int(os.environ.get("FINANCAS_PORT", "5001")),
        debug=os.environ.get("FINANCAS_DEBUG") == "1",
    )
