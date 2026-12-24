"""Testes das proteções do app. Usam um banco temporário."""
import base64
import os
import tempfile
import unittest

os.environ.setdefault("FINANCAS_DB", os.path.join(tempfile.mkdtemp(), "teste.sqlite"))

from app import app
from cotacoes import eh_ticker


class TesteSeguranca(unittest.TestCase):
    def setUp(self):
        app.config["SENHA"] = ""
        self.client = app.test_client()
        self.client.get("/")
        with self.client.session_transaction() as sessao:
            self.token = sessao["csrf_token"]

    def tearDown(self):
        app.config["SENHA"] = ""

    def test_recusa_host_desconhecido(self):
        resposta = self.client.get("/exportar/csv", headers={"Host": "atacante.example"})
        self.assertEqual(resposta.status_code, 400)

    def test_nao_redireciona_para_fora(self):
        for destino in ("/\t/x.example", "/\r\n/x", "//x.example", "/\\x.example"):
            resposta = self.client.post(
                "/tema/alternar", data={"csrf_token": self.token, "next": destino})
            self.assertEqual(resposta.headers["Location"], "/", repr(destino))

    def test_volta_para_a_pagina_do_app(self):
        resposta = self.client.post(
            "/tema/alternar", data={"csrf_token": self.token, "next": "/?periodo=anual"})
        self.assertEqual(resposta.headers["Location"], "/?periodo=anual")

    def test_paginas_nao_ficam_no_cache(self):
        self.assertEqual(self.client.get("/").headers["Cache-Control"], "no-store")

    def test_senha_quando_configurada(self):
        app.config["SENHA"] = "uma-senha-de-teste"
        self.assertEqual(self.client.get("/").status_code, 401)
        codigo = base64.b64encode(b"eu:uma-senha-de-teste").decode()
        cabecalho = {"Authorization": "Basic " + codigo}
        self.assertEqual(self.client.get("/", headers=cabecalho).status_code, 200)

    def test_ticker_so_com_letras_e_numeros_comuns(self):
        self.assertFalse(eh_ticker("PETR4\n"))
        self.assertFalse(eh_ticker("PETR\u0664"))


if __name__ == "__main__":
    unittest.main()
