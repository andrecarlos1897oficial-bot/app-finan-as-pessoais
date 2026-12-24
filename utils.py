"""Funções de apoio: validar o que foi digitado, formatar textos e somar valores.

Nenhuma função daqui usa o Flask ou o banco, então são fáceis de testar.
"""

import re
from datetime import datetime, timedelta, timezone
from decimal import Decimal

# O Brasil não tem mais horário de verão: Brasília é sempre UTC-3.
# Sem isto, o servidor da internet usaria o horário UTC, 3 horas adiantado.
FUSO_BRASILIA = timezone(timedelta(hours=-3))

VALOR_MAXIMO = Decimal("1000000000")  # limite de segurança: R$ 1 bilhão

# Formatos de valor aceitos no formulário
FORMATO_MILHAR = re.compile(r"^\d{1,3}(\.\d{3})+(,\d{1,2})?$")  # 1.234,56
FORMATO_VIRGULA = re.compile(r"^\d{1,9}(,\d{1,2})?$")           # 1234,56
FORMATO_PONTO = re.compile(r"^\d{1,9}(\.\d{1,2})?$")            # 1234.56

# Texto que uma planilha entenderia como fórmula (começa com = + - ou @)
FORMULA_CSV = re.compile(r"^[\s\x00-\x1f\x7f]*[=+\-@]")


class ErroValidacao(ValueError):
    """Erro com uma mensagem pronta para mostrar ao usuário."""


# ---------- Validação ----------

def parse_valor(texto):
    """Transforma o texto digitado em Decimal. Ex.: '1.234,56' -> 1234.56"""
    texto = (texto or "").strip()
    if texto.startswith("R$"):
        texto = texto[2:].strip()
    if not texto:
        raise ErroValidacao("Informe um valor.")

    if FORMATO_MILHAR.match(texto):
        texto = texto.replace(".", "").replace(",", ".")
    elif FORMATO_VIRGULA.match(texto):
        texto = texto.replace(",", ".")
    elif not FORMATO_PONTO.match(texto):
        raise ErroValidacao("Valor inválido. Use apenas números, como 1500,00.")

    valor = Decimal(texto)
    if valor <= 0:
        raise ErroValidacao("O valor precisa ser maior que zero.")
    if valor > VALOR_MAXIMO:
        raise ErroValidacao("Valor acima do limite permitido.")
    return valor.quantize(Decimal("0.01"))


def parse_quantidade(texto):
    """Quantidade de cotas. É opcional: em branco vale 0."""
    texto = (texto or "").strip()
    if not texto:
        return 0
    if not re.match(r"^[0-9]{1,9}$", texto) or int(texto) == 0:
        raise ErroValidacao("Quantidade inválida. Use um número inteiro, como 10.")
    return int(texto)


def limpar_texto(texto, rotulo, maximo=60, obrigatorio=True):
    """Tira espaços sobrando e confere o tamanho do texto."""
    texto = re.sub(r"[\x00-\x1f\x7f]", " ", texto or "")
    texto = " ".join(texto.split())
    if obrigatorio and not texto:
        raise ErroValidacao(f"Informe {rotulo}.")
    if len(texto) > maximo:
        raise ErroValidacao(f"Use no máximo {maximo} caracteres para {rotulo}.")
    return texto


def escolher_categoria(valor, permitidas, rotulo="uma categoria"):
    """Só aceita um valor que esteja na lista."""
    if valor not in permitidas:
        raise ErroValidacao(f"Escolha {rotulo} da lista.")
    return valor


# ---------- Data e hora ----------

def agora():
    """Data e hora atuais em Brasília, em qualquer servidor."""
    return datetime.now(FUSO_BRASILIA)


# ---------- Formatação ----------

def formatar_decimal(valor):
    """1234.5 -> '1.234,50'"""
    texto = f"{Decimal(valor):,.2f}"  # formato americano: 1,234.50
    return texto.replace(",", "X").replace(".", ",").replace("X", ".")


def formatar_brl(valor):
    """1234.5 -> 'R$ 1.234,50'"""
    return "R$ " + formatar_decimal(valor)


def formatar_data(texto):
    """'2026-12-23 09:08:00' -> '23/12/2026 09:08'"""
    try:
        return datetime.strptime(texto, "%Y-%m-%d %H:%M:%S").strftime("%d/%m/%Y %H:%M")
    except ValueError:
        return texto  # data em outro formato: mostra como está no banco


def proteger_celula_csv(valor):
    """Coloca um apóstrofo na frente para a planilha não executar fórmulas."""
    texto = str(valor)
    if FORMULA_CSV.match(texto):
        return "'" + texto
    return texto


# ---------- Contas ----------

def somar(linhas, campo="valor"):
    """Soma uma coluna de uma lista de registros."""
    total = Decimal("0")
    for linha in linhas:
        total += Decimal(linha[campo])
    return total


def montar_barras(total_receitas, total_despesas):
    """Dados do comparativo Entradas x Saídas. A maior barra ocupa 100%."""
    maior = max(total_receitas, total_despesas, Decimal("1"))
    return [
        {
            "id": "entradas", "rotulo": "Entradas",
            "valor": formatar_brl(total_receitas),
            "largura": round(float(total_receitas / maior * 100), 1),
        },
        {
            "id": "saidas", "rotulo": "Saídas",
            "valor": formatar_brl(total_despesas),
            "largura": round(float(total_despesas / maior * 100), 1),
        },
    ]
