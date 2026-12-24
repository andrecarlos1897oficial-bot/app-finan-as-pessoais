"""Testes do login com Google. O Google é simulado; nada vai para a internet."""
import os
import tempfile
import unittest
from unittest import mock

os.environ.setdefault("FINANCAS_DB", os.path.join(tempfile.mkdtemp(), "teste.sqlite"))

import login_google
from app import app

VAZIO = dict(SENHA="", FIREBASE="", NA_INTERNET=False,
             GOOGLE_CLIENT_ID="", GOOGLE_CLIENT_SECRET="", GOOGLE_EMAILS="")
LIGADO = dict(VAZIO, SENHA="uma-senha-de-teste", GOOGLE_CLIENT_ID="id-de-teste",
              GOOGLE_CLIENT_SECRET="segredo-de-teste", GOOGLE_EMAILS="Dona@exemplo.com")


class LoginComGoogle(unittest.TestCase):
    def setUp(self):
        app.config.update(LIGADO)
        self.client = app.test_client()

    def tearDown(self):
        app.config.update(VAZIO)

    def voltar_do_google(self, **pessoa):
        with mock.patch.object(login_google.oauth.google, "authorize_access_token",
                               return_value={"userinfo": pessoa}):
            return self.client.get("/entrar/google/retorno?code=x&state=y")

    def test_email_liberado_entra(self):
        self.voltar_do_google(email="dona@exemplo.com", email_verified=True)
        self.assertEqual(self.client.get("/").status_code, 200)

    def test_outra_conta_nao_entra(self):
        self.voltar_do_google(email="outra@exemplo.com", email_verified=True)
        self.assertEqual(self.client.get("/").status_code, 302)

    def test_email_nao_confirmado_nao_entra(self):
        self.voltar_do_google(email="dona@exemplo.com", email_verified=False)
        self.assertEqual(self.client.get("/").status_code, 302)

    def test_sair_da_lista_tira_o_acesso(self):
        self.voltar_do_google(email="dona@exemplo.com", email_verified=True)
        app.config["GOOGLE_EMAILS"] = "outra@exemplo.com"
        self.assertEqual(self.client.get("/").status_code, 302)

    def test_retorno_forjado_nao_entra(self):
        """Sem o "state" criado por nós, a biblioteca recusa."""
        resposta = self.client.get("/entrar/google/retorno?code=x&state=inventado")
        self.assertEqual(resposta.headers["Location"], "/entrar")
        self.assertEqual(self.client.get("/").status_code, 302)

    def test_endereco_recusado_nao_da_erro_500(self):
        resposta = self.client.get("/", base_url="http://atacante.example")
        self.assertEqual(resposta.status_code, 400)

    def test_desligado_sem_as_variaveis(self):
        app.config["GOOGLE_EMAILS"] = ""
        self.assertEqual(self.client.get("/entrar/google").status_code, 404)
        self.assertEqual(self.client.get("/entrar/google/retorno").status_code, 404)
        self.assertNotIn("Entrar com o Google", self.client.get("/entrar").get_data(as_text=True))


if __name__ == "__main__":
    unittest.main()
