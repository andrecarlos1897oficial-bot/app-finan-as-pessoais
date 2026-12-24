"""Testes de editar e excluir lançamentos. Usam um banco temporário, sem internet."""
import unittest
from unittest import mock

from test_demo import Base, app, banco, db_firebase, sistema

# tipo do endereço, tabela, registro salvo, formulário editado, coluna conferida
CASOS = [
    ("receitas", "receitas",
     {"valor": "10.00", "categoria": sistema.CATEGORIAS_RECEITA[0]},
     {"valor": "1.234,56", "categoria": sistema.CATEGORIAS_RECEITA[1]}, ("valor", "1234.56")),
    ("despesas", "despesas",
     {"valor": "10.00", "categoria": sistema.CATEGORIAS_DESPESA[0]},
     {"valor": "25", "categoria": sistema.CATEGORIAS_DESPESA[1]}, ("valor", "25.00")),
    ("reservas", "investimentos",
     {"valor": "10.00", "categoria": sistema.CATEGORIAS_INVESTIMENTO[0],
      "ativo": "PETR4", "quantidade": 1},
     {"valor": "30", "categoria": sistema.CATEGORIAS_INVESTIMENTO[0],
      "ativo": "VALE3", "quantidade": "7"}, ("quantidade", 7)),
    ("metas", "metas",
     {"nome": "Antiga", "valor_total": "10.00", "tipo": sistema.TIPOS_META[0]},
     {"nome": "Nova", "valor_total": "99", "tipo": sistema.TIPOS_META[1]}, ("nome", "Nova")),
    ("orcamentos", "orcamentos",
     {"nome": "Antigo", "valor": "10.00", "categoria": sistema.CATEGORIAS_ORCAMENTO[0]},
     {"nome": "Novo", "valor": "99", "categoria": sistema.CATEGORIAS_ORCAMENTO[1]},
     ("nome", "Novo")),
]


class ComoDono(Base):
    def setUp(self):
        super().setUp()
        # Os registros usam datas antigas para conferir que a edição não muda a data
        self.addCleanup(app.config.update, APAGAR_APOS_PRAZO=True)
        app.config["APAGAR_APOS_PRAZO"] = False
        self.enviar("/entrar", senha=app.config["SENHA"])

    def criar(self, tabela, dados, data="2020-01-15 10:00:00"):
        with app.app_context():
            return banco.inserir(tabela, dict(dados, criado_em=data))

    def obter(self, tabela, numero):
        with app.app_context():
            linha = banco.obter(tabela, str(numero))
        return dict(linha) if linha else None

    def test_edita_e_exclui_em_cada_categoria(self):
        for tipo, tabela, dados, novo, (coluna, esperado) in CASOS:
            with self.subTest(tipo):
                numero = self.criar(tabela, dados)
                base = f"/extratos/{tipo}/{numero}"
                lista = self.texto(f"/extratos/{tipo}?periodo=todos")
                if tabela == "metas":  # depois de criada, a meta só pode ser excluída
                    self.assertNotIn(base + "/editar", lista)
                else:
                    self.assertIn(base + "/editar", lista)
                self.assertIn(base + "/excluir", lista)

                self.assertEqual(self.client.get(base + "/editar").status_code, 200)
                self.assertEqual(self.enviar(base + "/editar", **novo).status_code, 302)
                salvo = self.obter(tabela, numero)
                self.assertEqual(salvo[coluna], esperado)
                self.assertEqual(salvo["criado_em"], "2020-01-15 10:00:00")

                # Só abrir a confirmação não apaga
                self.assertEqual(self.client.get(base + "/excluir").status_code, 200)
                self.assertIsNotNone(self.obter(tabela, numero))
                self.assertEqual(self.enviar(base + "/excluir").status_code, 302)
                self.assertIsNone(self.obter(tabela, numero))

    def test_formulario_vem_preenchido(self):
        numero = self.criar("receitas", {"valor": "1234.50",
                                         "categoria": sistema.CATEGORIAS_RECEITA[0]})
        pagina = self.texto(f"/extratos/receitas/{numero}/editar")
        self.assertIn('value="1.234,50"', pagina)
        self.assertIn("Editar receita", pagina)
        self.assertIn(f'action="/extratos/receitas/{numero}/editar"', pagina)

    def test_valor_invalido_nao_grava(self):
        numero = self.criar("receitas", CASOS[0][2])
        resposta = self.enviar(f"/extratos/receitas/{numero}/editar", valor="abc",
                               categoria=sistema.CATEGORIAS_RECEITA[0])
        self.assertEqual(resposta.status_code, 200)
        self.assertEqual(self.obter("receitas", numero)["valor"], "10.00")

    def test_sem_token_nao_exclui(self):
        numero = self.criar("receitas", CASOS[0][2])
        resposta = self.client.post(f"/extratos/receitas/{numero}/excluir")
        self.assertEqual(resposta.status_code, 400)
        self.assertIsNotNone(self.obter("receitas", numero))

    def test_sem_login_nao_exclui(self):
        numero = self.criar("receitas", CASOS[0][2])
        estranho = app.test_client()
        self.enviar(f"/extratos/receitas/{numero}/excluir", estranho)
        self.assertIsNotNone(self.obter("receitas", numero))

    def test_endereco_que_nao_existe(self):
        for endereco in ("/extratos/receitas/999/editar", "/extratos/nada/1/excluir",
                         "/extratos/receitas/1%20OR%201/excluir",
                         "/extratos/relatorios/1/editar"):
            self.assertEqual(self.client.get(endereco).status_code, 404, endereco)


class SemSenha(Base):
    def test_cookie_antigo_de_teste_nao_quebra_a_tela(self):
        self.enviar("/demo")
        app.config["SENHA"] = ""
        resposta = self.client.get("/extratos/receitas")
        self.assertEqual(resposta.status_code, 200)
        self.assertIn("7.777", resposta.get_data(as_text=True))


class NoModoDeTeste(Base):
    def test_visitante_nao_alcanca_o_registro_do_dono(self):
        self.enviar("/demo")  # o dono tem uma receita com id 1
        self.assertEqual(self.client.get("/extratos/receitas/1/editar").status_code, 404)
        self.assertEqual(self.enviar("/extratos/receitas/1/excluir").status_code, 404)
        with app.app_context():
            self.assertEqual(banco.obter("receitas", "1")["categoria"], "Segredo do dono")

    def test_visitante_exclui_o_proprio(self):
        self.enviar("/demo")
        self.lancar(valor="55")
        self.assertEqual(self.enviar("/extratos/receitas/1/excluir").status_code, 302)
        self.assertNotIn("55,00", self.texto("/extratos/receitas"))
        with app.app_context():
            self.assertIsNotNone(banco.obter("receitas", "1"))


class NoFirebase(unittest.TestCase):
    def setUp(self):
        self.falso = mock.MagicMock()
        self.troca = mock.patch.object(db_firebase, "_cliente", self.falso)
        self.troca.start()
        app.config["FIREBASE"] = "ligado"

    def tearDown(self):
        self.troca.stop()
        app.config["FIREBASE"] = ""

    def test_atualiza_sem_mudar_a_data(self):
        with app.app_context():
            banco.atualizar("receitas", "abc", {"valor": "2.00", "categoria": "x",
                                                "criado_em": "1999", "intruso": "y"})
        self.falso.collection().document.assert_called_with("abc")
        self.falso.collection().document().update.assert_called_with(
            {"valor": "2.00", "categoria": "x"})

    def test_exclui_o_documento_certo(self):
        with app.app_context():
            banco.excluir("despesas", "abc")
        self.falso.collection.assert_called_with("despesas")
        self.falso.collection().document().delete.assert_called_once_with()

    def test_visitante_mexe_so_no_espaco_dele(self):
        with app.test_request_context():
            sistema.session["demo"] = "teste-1"
            banco.excluir("receitas", "abc")
        self.falso.collection.assert_any_call("demo")
        self.falso.collection().document.assert_any_call("teste-1")

    def test_lista_traz_o_id(self):
        documento = mock.Mock(id="abc")
        documento.to_dict.return_value = {"valor": "1.00"}
        self.falso.collection().order_by().stream.return_value = [documento]
        with app.app_context():
            self.assertEqual(banco.listar("receitas"), [{"valor": "1.00", "id": "abc"}])


if __name__ == "__main__":
    unittest.main()
