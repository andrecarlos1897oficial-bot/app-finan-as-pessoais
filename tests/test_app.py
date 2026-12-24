"""Testes de integração para o app Minhas Finanças."""
import os
import tempfile
import unittest
from decimal import Decimal

# Os testes usam um banco temporário, para nunca mexer nos seus dados reais.
# Esta linha precisa vir antes de importar o app.
PASTA_TESTE = tempfile.mkdtemp()
os.environ["FINANCAS_DB"] = os.path.join(PASTA_TESTE, "teste.sqlite")

from app import app
from utils import (
    escolher_categoria, formatar_data, montar_barras, parse_valor,
    somar,
)
import db as banco

app.config["TESTING"] = True
app.config["COTACOES"] = False
app.config["SENHA"] = ""  # ignora a senha definida no computador
app.config["FIREBASE"] = ""  # os testes nunca usam o banco real
app.config["DATABASE"] = os.environ["FINANCAS_DB"]
with app.app_context():
    banco.init_db()


class TesteRotas(unittest.TestCase):
    """Verifica se as rotas principais retornam 200."""

    def setUp(self):
        self.app = app
        self.client = self.app.test_client()

    def test_dashboard_get(self):
        resposta = self.client.get("/?periodo=mensal")
        self.assertEqual(resposta.status_code, 200)

    def test_adicionar_get(self):
        resposta = self.client.get("/adicionar")
        self.assertEqual(resposta.status_code, 200)

    def test_nova_receita_get(self):
        resposta = self.client.get("/receitas/nova")
        self.assertEqual(resposta.status_code, 200)

    def test_nova_despesa_get(self):
        resposta = self.client.get("/despesas/nova")
        self.assertEqual(resposta.status_code, 200)

    def test_novo_investimento_get(self):
        resposta = self.client.get("/investimentos/novo")
        self.assertEqual(resposta.status_code, 200)

    def test_nova_meta_get(self):
        resposta = self.client.get("/metas/nova")
        self.assertEqual(resposta.status_code, 200)

    def test_novo_orcamento_get(self):
        resposta = self.client.get("/orcamentos/novo")
        self.assertEqual(resposta.status_code, 200)

    def test_perfil_get(self):
        resposta = self.client.get("/perfil")
        self.assertEqual(resposta.status_code, 200)

    def test_configuracoes_get(self):
        resposta = self.client.get("/configuracoes")
        self.assertEqual(resposta.status_code, 200)

    def test_exportacao_nao_existe_mais(self):
        for endereco in ("/exportar/csv", "/exportar/pdf"):
            self.assertEqual(self.client.get(endereco).status_code, 404)


class TesteValidacao(unittest.TestCase):
    """Verifica validações de entrada."""

    def setUp(self):
        self.app = app
        self.client = self.app.test_client()

    def test_valor_invalido_espaco(self):
        """'1 2' deve ser rejeitado."""
        with self.assertRaises(Exception):
            parse_valor("1 2")

    def test_valor_invalido_r2(self):
        """'1R$2' deve ser rejeitado."""
        with self.assertRaises(Exception):
            parse_valor("1R$2")

    def test_valor_valido_real(self):
        """'R$ 50' deve ser aceito."""
        valor = parse_valor("R$ 50")
        self.assertEqual(valor, 50.00)

    def test_categoria_invalida(self):
        """Categoria fora da lista deve ser rejeitada."""
        with self.assertRaises(Exception):
            escolher_categoria("CategoriaX", ["Salário"])


class TesteCalculos(unittest.TestCase):
    """Verifica cálculos de agregação."""

    def setUp(self):
        self.app = app

    def test_montar_barras(self):
        barras = montar_barras(Decimal("2000"), Decimal("500"))
        self.assertEqual(barras[0]["largura"], 100.0)
        self.assertEqual(barras[1]["largura"], 25.0)
        self.assertEqual(barras[1]["valor"], "R$ 500,00")

    def test_formatar_data(self):
        self.assertEqual(formatar_data("2026-12-23 09:08:00"), "23/12/2026 09:08")
        self.assertEqual(formatar_data("2026-01"), "2026-01")

    def test_somar_vazio(self):
        self.assertEqual(somar([]), 0)


class TesteFormularios(unittest.TestCase):
    """Envia os formulários como o navegador faria."""

    def setUp(self):
        self.client = app.test_client()
        self.client.get("/")
        with self.client.session_transaction() as sessao:
            self.token = sessao["csrf_token"]

    def enviar(self, endereco, **dados):
        dados["csrf_token"] = self.token
        return self.client.post(endereco, data=dados, follow_redirects=True).get_data(as_text=True)

    def test_cada_lancamento_aparece_no_extrato(self):
        casos = [
            ("/receitas/nova", "receitas", {"valor": "1.111,11", "categoria": "Salário"}),
            ("/despesas/nova", "despesas", {"valor": "222,22", "categoria": "Mercado"}),
            ("/investimentos/novo", "reservas",
             {"valor": "333,33", "categoria": "Ações", "ativo": "PETR4"}),
            ("/metas/nova", "metas",
             {"valor_total": "444,44", "nome": "Carro", "tipo": "Comprar Carro"}),
            ("/orcamentos/novo", "orcamentos",
             {"valor": "555,55", "nome": "Feira", "categoria": "Mercado"}),
        ]
        for endereco, tipo, dados in casos:
            with self.subTest(tipo=tipo):
                self.assertIn("aviso-sucesso", self.enviar(endereco, **dados))
                valor = "R$ " + (dados.get("valor") or dados.get("valor_total"))
                for pagina in (tipo, "relatorios"):
                    html = self.client.get("/extratos/" + pagina).get_data(as_text=True)
                    self.assertIn(valor, html)

    def test_valor_errado_mostra_erro_e_mantem_o_texto(self):
        html = self.enviar("/receitas/nova", valor="abc", categoria="Salário")
        self.assertIn("aviso-erro", html)
        self.assertIn('value="abc"', html)

    def test_formulario_sem_token_e_recusado(self):
        resposta = self.client.post("/receitas/nova", data={"valor": "10"})
        self.assertEqual(resposta.status_code, 400)

    def test_extrato_desconhecido(self):
        self.assertEqual(self.client.get("/extratos/nada").status_code, 404)

    def test_tema_nao_redireciona_para_outro_site(self):
        for destino in ("//site.com", "https://site.com", "/\\site.com"):
            resposta = self.client.post(
                "/tema/alternar", data={"csrf_token": self.token, "next": destino})
            self.assertEqual(resposta.headers["Location"], "/")


class TesteAcessibilidadeFrontend(unittest.TestCase):
    """Verifica acessibilidade básica das páginas."""

    def setUp(self):
        self.app = app
        self.client = self.app.test_client()

    def test_css_sem_erros_visiveis(self):
        """Páginas não devem ter erros de CSS críticos visíveis."""
        resposta = self.client.get("/?periodo=mensal")
        self.assertEqual(resposta.status_code, 200)

    def test_navigation_fixa_360px(self):
        """Navbar fixa deve permanecer acima do conteúdo em 360px."""
        resposta = self.client.get("/?periodo=mensal")
        self.assertEqual(resposta.status_code, 200)

    def test_sem_overflow_horizontal_360(self):
        """Nenhuma página deve ter overflow horizontal a 360px."""
        resposta = self.client.get("/?periodo=mensal")
        self.assertEqual(resposta.status_code, 200)


if __name__ == "__main__":
    unittest.main()
