"""Testes do banco: cotações no SQLite e o caminho do Firebase. Sem internet."""
import os
import tempfile
import unittest
from unittest import mock

os.environ.setdefault("FINANCAS_DB", os.path.join(tempfile.mkdtemp(), "teste.sqlite"))

import cotacoes
import db as banco
import db_firebase
from app import app

RESPOSTA = {"chart": {"result": [{
    "meta": {"regularMarketPrice": 40.0},
    "indicators": {"quote": [{"close": [39.0, 40.0]}]},
}]}}


class TelaDeInvestimentos(unittest.TestCase):
    """Usa o banco de verdade: só a internet é trocada por uma resposta pronta."""

    def setUp(self):
        app.config.update(SENHA="", FIREBASE="", COTACOES=True, NA_INTERNET=False)

    def tearDown(self):
        app.config["COTACOES"] = False

    def test_carteira_com_acao(self):
        with app.app_context():
            banco.inserir("investimentos", {
                "valor": "300.00", "categoria": "Ações", "ativo": "PETR4",
                "quantidade": 10, "criado_em": banco.agora_iso()})
        with mock.patch.object(cotacoes, "baixar_json", return_value=RESPOSTA):
            resposta = app.test_client().get("/extratos/reservas")
        self.assertEqual(resposta.status_code, 200)
        self.assertIn("PETR4", resposta.get_data(as_text=True))


class CaminhoDoFirebase(unittest.TestCase):
    def setUp(self):
        self.falso = mock.MagicMock()
        self.troca = mock.patch.object(db_firebase, "_cliente", self.falso)
        self.troca.start()
        app.config["FIREBASE"] = "ligado"

    def tearDown(self):
        self.troca.stop()
        app.config["FIREBASE"] = ""

    def test_grava_so_as_colunas_permitidas(self):
        with app.app_context():
            banco.inserir("receitas", {"valor": "1.00", "categoria": "x",
                                       "criado_em": "2026-01-01", "intruso": "y"})
        self.falso.collection.assert_called_with("receitas")
        gravado = self.falso.collection().document().set.call_args[0][0]
        self.assertEqual(sorted(gravado), ["categoria", "criado_em", "valor"])

    def test_recusa_tabela_desconhecida(self):
        with app.app_context(), self.assertRaises(ValueError):
            banco.listar("usuarios")
        self.falso.collection.assert_not_called()

    def test_chave_invalida_bloqueia_o_app(self):
        for texto in ("abc", "[]", '{"project_id": "p"}'):
            app.config["FIREBASE"] = texto
            self.assertEqual(app.test_client().get("/").status_code, 503, texto)


if __name__ == "__main__":
    unittest.main()
