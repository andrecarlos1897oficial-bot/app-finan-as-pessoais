"""Testes do orçamento: contas, tela e avisos. Banco temporário, sem internet."""
import unittest
from decimal import Decimal

from test_demo import Base, app, banco, sistema

from orcamento import categoria_do_orcamento, montar_orcamentos


def linha(categoria, valor):
    return {"categoria": categoria, "valor": valor}


class Contas(unittest.TestCase):
    def test_junta_nomes_diferentes(self):
        self.assertEqual(categoria_do_orcamento("Combustível"), "Transporte/Combustível")
        self.assertEqual(categoria_do_orcamento("Moradia/Contas"), "Contas/Moradia")
        self.assertEqual(categoria_do_orcamento("Lazer"), "Lazer")

    def test_situacoes_e_totais(self):
        painel = montar_orcamentos(
            [linha("Mercado", "100"), linha("Lazer", "100"),
             linha("Transporte/Combustível", "100"), linha("Lazer", "100")],
            [linha("Mercado", "120"), linha("Combustível", "50"),
             linha("Público", "30"), linha("Pets", "10")],
            [linha("Salário", "1000")], ["Mercado", "Lazer", "Pets", "Saúde"])
        cartoes = {c["categoria"]: c for c in painel["cartoes"]}
        self.assertEqual(cartoes["Mercado"]["situacao"], "estourado")
        self.assertEqual(cartoes["Mercado"]["excesso"], Decimal("20"))
        self.assertEqual(cartoes["Mercado"]["largura"], 100)
        self.assertEqual(cartoes["Transporte/Combustível"]["situacao"], "atencao")
        self.assertEqual(len(cartoes["Transporte/Combustível"]["despesas"]), 2)
        self.assertEqual(cartoes["Lazer"]["limite"], Decimal("200"))
        self.assertEqual((cartoes["Pets"]["situacao"], cartoes["Saúde"]["situacao"]), ("sem", "sem"))
        self.assertEqual(painel["total"]["limite"], Decimal("400"))
        self.assertEqual(painel["total"]["gasto"], Decimal("200"))
        self.assertEqual(painel["gasto"], Decimal("210"))
        self.assertEqual(painel["a_planejar"], Decimal("600"))

    def test_sem_nada(self):
        painel = montar_orcamentos([], [], [], ["Mercado"])
        self.assertEqual((painel["cartoes"][0]["situacao"], painel["total"]["usado"]), ("sem", 0))


class Tela(Base):
    def setUp(self):
        super().setUp()
        self.enviar("/entrar", senha=app.config["SENHA"])
        self.enviar("/orcamentos/novo", nome="Feira", valor="100", categoria="Mercado")

    def gastar(self, valor, categoria="Mercado"):
        self.enviar("/despesas/nova", valor=valor, categoria=categoria)
        return self.texto("/despesas/nova")

    def test_avisa_perto_do_limite_e_quando_estoura(self):
        self.assertIn("já usou 85% do orçamento de Mercado", self.gastar("85"))
        self.assertIn("orçamento de Mercado estourou em R$ 25,00", self.gastar("40"))

    def test_sem_aviso_quando_ha_folga(self):
        self.assertNotIn("orçamento de Mercado", self.gastar("10"))

    def test_painel_mostra_gasto_e_categorias(self):
        self.gastar("30")
        pagina = self.texto("/extratos/orcamentos")
        self.assertIn("R$ 30,00 de R$ 100,00 (30%)", pagina)
        self.assertIn("Restam R$ 70,00", pagina)
        for categoria in sistema.CATEGORIAS_ORCAMENTO:
            self.assertIn(categoria, pagina)

    def limites(self):
        with app.app_context():
            return [(l["categoria"], l["valor"]) for l in banco.listar("orcamentos")]

    def test_define_troca_e_remove_o_limite(self):
        self.enviar("/orcamentos/limite", categoria="Lazer", valor="50")
        self.enviar("/orcamentos/limite", categoria="Mercado", valor="250")
        self.assertEqual(sorted(self.limites()), [("Lazer", "50.00"), ("Mercado", "250.00")])
        self.enviar("/orcamentos/limite/remover", categoria="Mercado")
        self.assertEqual(self.limites(), [("Lazer", "50.00")])

    def test_recusa_limite_invalido_e_sem_token(self):
        self.enviar("/orcamentos/limite", categoria="Inventada", valor="50")
        self.enviar("/orcamentos/limite", categoria="Lazer", valor="-1")
        self.assertEqual(self.client.post("/orcamentos/limite/remover",
                                          data={"categoria": "Mercado"}).status_code, 400)
        self.assertEqual(self.limites(), [("Mercado", "100.00")])

    def test_despesa_lancada_na_tela_volta_para_ela(self):
        resposta = self.enviar("/despesas/nova?origem=orcamentos", valor="10", categoria="Mercado")
        self.assertEqual(resposta.headers["Location"], "/extratos/orcamentos")

    def test_visitante_define_limite_sem_tocar_no_do_dono(self):
        self.enviar("/perfil/logout")
        self.enviar("/demo")
        self.enviar("/orcamentos/limite", categoria="Mercado", valor="999")
        self.assertIn("999,00", self.texto("/extratos/orcamentos"))
        self.enviar("/perfil/logout")
        self.assertEqual(self.limites(), [("Mercado", "100.00")])

    def test_link_ja_marca_a_categoria(self):
        pagina = self.texto("/orcamentos/novo?categoria=Viagem")
        self.assertRegex(pagina, r'value="Viagem" required\s+checked')


if __name__ == "__main__":
    unittest.main()
