"""Testes das metas: contas, aportes, plano mensal e tela. Banco temporário."""
import os
import sqlite3
import unittest
from datetime import date
from decimal import Decimal

from test_demo import Base, app, banco

from metas import mensal_para, montar_metas

HOJE = date(2026, 12, 24)


class Contas(unittest.TestCase):
    def test_progresso_previsao_e_mes(self):
        metas = [{"id": 1, "nome": "Carro", "tipo": "x", "valor_total": "1000", "mensal": "300"}]
        aportes = [{"meta_id": "1", "valor": "100", "criado_em": "2026-12-01 10:00:00"},
                   {"meta_id": "9", "valor": "500", "criado_em": "2026-12-01 10:00:00"}]
        painel = montar_metas(metas, aportes, HOJE)
        meta = painel["cartoes"][0]
        self.assertEqual((meta["guardado"], meta["falta"], meta["usado"]), (100, 900, 10))
        self.assertEqual((meta["meses"], meta["previsao"], meta["falta_no_mes"]), (3, "02/2027", 200))

    def test_concluida_e_sem_plano(self):
        metas = [{"id": 1, "nome": "a", "tipo": "x", "valor_total": "50", "mensal": ""}]
        aportes = [{"meta_id": "1", "valor": "80", "criado_em": "2026-12-01 10:00:00"}]
        painel = montar_metas(metas, aportes, HOJE)
        self.assertEqual(painel["cartoes"][0]["situacao"], "concluida")
        self.assertEqual((painel["guardado"], painel["falta"], painel["usado"]), (50, 0, 100))

    def test_mensal_arredonda_para_cima(self):
        self.assertEqual(mensal_para(Decimal("100"), 3), Decimal("33.34"))


class Tela(Base):
    def setUp(self):
        super().setUp()
        self.enviar("/entrar", senha=app.config["SENHA"])
        self.enviar("/metas/nova", nome="Viagem boa", valor_total="1200",
                    tipo="Viagem dos Sonhos", mensal="100")

    def linhas(self, tabela):
        with app.app_context():
            return [dict(l) for l in banco.listar(tabela)]

    def test_aplica_na_meta_e_mostra_na_tela(self):
        self.enviar("/metas/1/aporte", valor="100")
        pagina = self.texto("/extratos/metas")
        self.assertIn("R$ 100,00 de R$ 1.200,00", pagina)
        self.assertIn("Mês em dia", pagina)
        self.assertRegex(pagina, r"11\s+meses")

    def test_plano_por_prazo_na_criacao(self):
        self.enviar("/metas/nova", nome="Casa", valor_total="1200", tipo="Outros",
                    meses="7", mensal="")
        self.assertIn("171.43", [m["mensal"] for m in self.linhas("metas")])

    def test_meta_criada_so_adiciona_ou_exclui(self):
        pagina = self.texto("/extratos/metas")
        self.assertIn("Adicionar na meta", pagina)
        self.assertIn("Excluir meta", pagina)
        for sumiu in ('name="mensal"', 'name="meses"', "/editar", "Meta batida"):
            self.assertNotIn(sumiu, pagina)
        self.assertNotIn("/extratos/metas/1/editar", self.texto("/extratos/relatorios"))

    def test_botao_de_meta_batida(self):
        self.enviar("/metas/1/aporte", valor="1200")
        pagina = self.texto("/extratos/metas")
        self.assertIn("Meta batida!", pagina)
        self.assertNotIn("Adicionar na meta", pagina)

    def test_meta_batida_vai_para_concluidas(self):
        self.enviar("/metas/1/aporte", valor="1200")
        self.enviar("/metas/1/concluir")
        pagina = self.texto("/extratos/metas")
        self.assertIn("Metas concluídas", pagina)
        self.assertIn("Excluir meta", pagina)
        for sumiu in ("Meta batida!", "Adicionar na meta", "Em andamento"):
            self.assertNotIn(sumiu, pagina)

    def test_nao_conclui_antes_da_hora(self):
        self.enviar("/metas/1/concluir")
        self.assertEqual(self.linhas("metas")[0]["concluida"], "")
        self.assertEqual(self.client.post("/metas/1/concluir").status_code, 400)

    def test_entradas_invalidas(self):
        self.enviar("/metas/1/aporte", valor="-5")
        self.enviar("/metas/nova", nome="Ruim", valor_total="10", tipo="Outros", meses="0")
        self.assertEqual(self.linhas("aportes"), [])
        self.assertEqual(len(self.linhas("metas")), 1)
        self.assertEqual(self.enviar("/metas/999/aporte", valor="1").status_code, 404)
        self.assertEqual(self.client.post("/metas/1/aporte", data={"valor": "1"}).status_code, 400)

    def test_excluir_meta_apaga_os_aportes(self):
        self.enviar("/metas/1/aporte", valor="10")
        self.enviar("/extratos/metas/1/excluir")
        self.assertEqual((self.linhas("metas"), self.linhas("aportes")), ([], []))

    def test_editar_sem_o_plano_mantem_o_mensal(self):
        self.enviar("/extratos/metas/1/editar", nome="Outra", valor_total="900", tipo="Outros")
        self.assertEqual(self.linhas("metas")[0]["mensal"], "100.00")

    def test_visitante_nao_guarda_na_meta_do_dono(self):
        self.enviar("/perfil/logout")
        self.enviar("/demo")
        self.assertEqual(self.enviar("/metas/1/aporte", valor="5").status_code, 404)


class BancoAntigo(Base):
    def test_ganha_a_coluna_mensal(self):
        caminho = os.path.join(self.pasta.name, "antigo.sqlite")
        antigo = sqlite3.connect(caminho)
        antigo.execute("CREATE TABLE metas (id INTEGER PRIMARY KEY, nome TEXT, "
                       "valor_total TEXT, tipo TEXT, criado_em TEXT)")
        antigo.close()
        app.config["DATABASE"] = caminho
        with app.app_context():
            banco.init_db()
            colunas = [c["name"] for c in banco.get_db().execute("PRAGMA table_info(metas)")]
        self.assertIn("mensal", colunas)
        self.assertIn("concluida", colunas)


if __name__ == "__main__":
    unittest.main()
