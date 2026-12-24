"""Testes do modo de teste: isolamento, limites e apagamento. Sem internet."""
import os
import tempfile
import unittest
from unittest import mock

os.environ.setdefault("FINANCAS_DB", os.path.join(tempfile.mkdtemp(), "teste.sqlite"))

import app as sistema
import db as banco
import db_firebase
import demo

app = sistema.app
SENHA = "uma-senha-de-teste"
VAZIO = dict(SENHA="", FIREBASE="", NA_INTERNET=False, COTACOES=False)


class Base(unittest.TestCase):
    def setUp(self):
        self.pasta = tempfile.TemporaryDirectory()
        self.banco_anterior = app.config["DATABASE"]
        app.config.update(VAZIO, SENHA=SENHA,
                          DATABASE=os.path.join(self.pasta.name, "dono.sqlite"))
        sistema.TESTES_CRIADOS.clear()
        sistema.ULTIMA_LIMPEZA["hora"] = 0
        with app.app_context():
            banco.init_db()
            banco.inserir("receitas", {"valor": "7777.00", "categoria": "Segredo do dono",
                                       "criado_em": banco.agora_iso()})
        self.client = app.test_client()

    def tearDown(self):
        app.config.update(VAZIO, DATABASE=self.banco_anterior)
        self.pasta.cleanup()

    def enviar(self, endereco, client=None, **dados):
        client = client or self.client
        client.get("/entrar")
        with client.session_transaction() as sessao:
            sessao.setdefault("csrf_token", "token-de-teste")
            dados["csrf_token"] = sessao["csrf_token"]
        return client.post(endereco, data=dados)

    def lancar(self, client=None, valor="10"):
        return self.enviar("/receitas/nova", client, valor=valor,
                           categoria=sistema.CATEGORIAS_RECEITA[0])

    def demos(self):
        with app.app_context():
            return banco.listar_demos()

    def texto(self, endereco, client=None):
        return (client or self.client).get(endereco).get_data(as_text=True)


class Isolamento(Base):
    def test_visitante_nao_ve_os_dados_do_dono(self):
        self.enviar("/demo")
        for endereco in ("/", "/extratos/relatorios", "/extratos/receitas", "/exportar/csv"):
            resposta = self.client.get(endereco)
            self.assertEqual(resposta.status_code, 200, endereco)
            self.assertNotIn("7.777", resposta.get_data(as_text=True), endereco)
            self.assertNotIn("Segredo do dono", resposta.get_data(as_text=True), endereco)

    def test_lancamento_do_teste_nao_chega_ao_dono(self):
        self.enviar("/demo")
        self.lancar(valor="55")
        self.assertIn("55,00", self.texto("/extratos/receitas"))
        dono = app.test_client()
        self.enviar("/entrar", dono, senha=SENHA)
        self.assertNotIn("55,00", self.texto("/extratos/receitas", dono))

    def test_um_visitante_nao_ve_o_outro(self):
        self.enviar("/demo")
        self.lancar(valor="55")
        outro = app.test_client()
        self.enviar("/demo", outro)
        self.assertNotIn("55,00", self.texto("/extratos/receitas", outro))

    def test_perfil_e_seguranca_sao_negados(self):
        self.enviar("/demo")
        for endereco in ("/perfil", "/seguranca"):
            self.assertEqual(self.client.get(endereco).headers["Location"], "/")

    def test_sem_token_nao_comeca_teste(self):
        self.assertEqual(self.client.post("/demo").status_code, 400)

    def test_quem_entra_com_senha_sai_do_teste(self):
        self.enviar("/demo")
        self.enviar("/entrar", senha=SENHA)
        self.assertIn("Segredo do dono", self.texto("/extratos/relatorios") + self.texto("/exportar/csv"))


class LimitesEApagamento(Base):
    def test_sair_apaga_na_hora(self):
        self.enviar("/demo")
        self.enviar("/perfil/logout")
        self.assertEqual(self.demos(), [])
        self.assertEqual(self.client.get("/").status_code, 302)

    def test_copia_do_cookie_nao_volta_depois_de_sair(self):
        self.enviar("/demo")
        copia = self.client.get_cookie("session").value
        self.enviar("/perfil/logout")
        outro = app.test_client()
        outro.set_cookie("session", copia)
        self.assertEqual(outro.get("/").status_code, 302)
        self.assertEqual(self.demos(), [])

    def test_vence_em_24_horas_e_e_apagado(self):
        self.enviar("/demo")
        with mock.patch("demo.time.time", return_value=__import__("time").time() + demo.DURACAO + 1):
            self.assertEqual(self.client.get("/").status_code, 302)
            sistema.ULTIMA_LIMPEZA["hora"] = 0
            self.assertEqual(self.client.get("/limpar-demo").status_code, 200)
        self.assertEqual(self.demos(), [])

    def test_limpeza_nao_apaga_o_que_vale_nem_o_dono(self):
        self.enviar("/demo")
        sistema.ULTIMA_LIMPEZA["hora"] = 0
        self.client.get("/limpar-demo")
        self.assertEqual(len(self.demos()), 1)
        self.assertTrue(os.path.exists(app.config["DATABASE"]))

    def test_limite_de_lancamentos(self):
        self.enviar("/demo")
        with mock.patch.object(demo, "MAXIMO_DE_LANCAMENTOS", 2):
            for _ in range(3):
                self.lancar()
        self.assertEqual(self.texto("/exportar/csv").count("receita;"), 2)

    def test_limite_por_endereco(self):
        for _ in range(demo.MAXIMO_POR_ENDERECO + 1):
            self.enviar("/demo", app.test_client())
        self.assertEqual(len(self.demos()), demo.MAXIMO_POR_ENDERECO)

    def test_limite_de_visitantes(self):
        with mock.patch.object(demo, "MAXIMO_DE_VISITANTES", 1):
            self.enviar("/demo", app.test_client())
            self.enviar("/demo", app.test_client())
        self.assertEqual(len(self.demos()), 1)


class NoFirebase(unittest.TestCase):
    """O visitante só pode tocar em demo/<id>, nunca nas coleções do dono."""

    def test_caminhos_separados(self):
        falso = mock.MagicMock()
        with mock.patch.object(db_firebase, "_cliente", falso):
            db_firebase.inserir("receitas", {"valor": "1"}, "abc")
            db_firebase.listar("receitas", None, "abc")
            db_firebase.obter_cotacao("PETR4", "abc")
            db_firebase.salvar_cotacao("PETR4", "{}", 1, "abc")
        self.assertEqual({c.args for c in falso.collection.call_args_list}, {("demo",)})


if __name__ == "__main__":
    unittest.main()
