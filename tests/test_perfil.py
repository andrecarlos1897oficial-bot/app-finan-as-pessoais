"""Testes do tema, do perfil e do login. Usam um banco temporário."""
import os
import tempfile
import unittest

os.environ.setdefault("FINANCAS_DB", os.path.join(tempfile.mkdtemp(), "teste.sqlite"))

import app as sistema

app = sistema.app
SENHA = "uma-senha-de-teste"


class Base(unittest.TestCase):
    def setUp(self):
        app.config["SENHA"] = ""
        app.config["NA_INTERNET"] = False
        app.config["CHAVE_DO_AMBIENTE"] = ""
        app.config["FIREBASE"] = ""
        sistema.TENTATIVAS.clear()
        self.client = app.test_client()

    def tearDown(self):
        app.config["SENHA"] = ""
        app.config["NA_INTERNET"] = False

    def enviar(self, endereco, **dados):
        self.client.get("/entrar")
        with self.client.session_transaction() as sessao:
            dados["csrf_token"] = sessao["csrf_token"]
        return self.client.post(endereco, data=dados)

    def pagina(self, endereco="/"):
        return self.client.get(endereco).get_data(as_text=True)


class TesteTema(Base):
    def test_abre_no_escuro(self):
        self.assertIn('data-theme="escuro"', self.pagina())

    def test_escolha_vale_em_todas_as_paginas(self):
        self.enviar("/tema/alternar", next="/")
        for endereco in ("/", "/perfil", "/configuracoes", "/receitas/nova"):
            self.assertIn('data-theme="claro"', self.pagina(endereco))


class TestePerfil(Base):
    def test_salva_nome_e_email(self):
        self.enviar("/perfil", nome="José", email="jose@exemplo.com")
        html = self.pagina("/perfil")
        self.assertIn('value="José"', html)
        self.assertIn('value="jose@exemplo.com"', html)


class TesteLogin(Base):
    def setUp(self):
        super().setUp()
        app.config["SENHA"] = SENHA

    def test_pede_a_senha(self):
        for endereco in ("/", "/extratos/receitas", "/perfil"):
            resposta = self.client.get(endereco)
            self.assertEqual(resposta.headers["Location"], "/entrar")

    def test_entra_e_sai(self):
        self.enviar("/entrar", senha=SENHA)
        self.assertEqual(self.client.get("/").status_code, 200)
        self.enviar("/perfil/logout")
        self.assertEqual(self.client.get("/").status_code, 302)

    def test_trocar_a_senha_desconecta(self):
        self.enviar("/entrar", senha=SENHA)
        app.config["SENHA"] = "outra-senha-de-teste"
        self.assertEqual(self.client.get("/").status_code, 302)

    def test_bloqueia_depois_de_cinco_erros(self):
        for _ in range(5):
            self.enviar("/entrar", senha="errada")
        self.enviar("/entrar", senha=SENHA)
        self.assertEqual(self.client.get("/").status_code, 302)

    def test_login_vence_mesmo_em_uso(self):
        self.enviar("/entrar", senha=SENHA)
        with self.client.session_transaction() as sessao:
            sessao["entrou_em"] -= sistema.DURACAO_DO_LOGIN + 1
        self.assertEqual(self.client.get("/").status_code, 302)


class TesteBloqueio(Base):
    def conferir_bloqueio(self):
        for endereco in ("/", "/extratos/receitas", "/entrar", "/nao-existe"):
            self.assertEqual(self.client.get(endereco).status_code, 503, endereco)
        dados = {"valor": "10"}
        self.assertEqual(self.client.post("/receitas/nova", data=dados).status_code, 503)

    def test_internet_sem_senha(self):
        app.config["NA_INTERNET"] = True
        self.conferir_bloqueio()

    def test_internet_sem_chave_fixa(self):
        app.config["NA_INTERNET"] = True
        app.config["SENHA"] = "a" * 12
        app.config["CHAVE_DO_AMBIENTE"] = "c" * 31
        self.conferir_bloqueio()

    def test_erros_vencidos_sao_apagados(self):
        app.config["SENHA"] = SENHA
        sistema.TENTATIVAS["antigo"] = [0]
        self.enviar("/entrar", senha="errada")
        self.assertNotIn("antigo", sistema.TENTATIVAS)

    def test_senha_curta(self):
        app.config["SENHA"] = "a" * 11
        self.conferir_bloqueio()

    def test_internet_com_senha_boa(self):
        app.config["NA_INTERNET"] = True
        app.config["SENHA"] = "a" * 12
        app.config["CHAVE_DO_AMBIENTE"] = "c" * 32
        self.assertEqual(self.client.get("/entrar").status_code, 200)


if __name__ == "__main__":
    unittest.main()
