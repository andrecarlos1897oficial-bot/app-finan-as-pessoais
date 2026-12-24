"""Testes das cotações. Nenhum deles usa a internet."""
import time
import unittest
from decimal import Decimal

from cotacoes import eh_ticker, ler_resposta, montar_carteira


class TesteCotacoes(unittest.TestCase):
    def test_reconhece_ticker(self):
        self.assertTrue(eh_ticker("PETR4"))
        self.assertTrue(eh_ticker("MXRF11"))
        self.assertFalse(eh_ticker("TESOURO SELIC 2029"))
        self.assertFalse(eh_ticker("../X"))

    def test_le_a_resposta(self):
        agora = time.time()
        dados = {"chart": {"result": [{
            "meta": {"regularMarketPrice": 11.0},
            "indicators": {"quote": [{"close": [9.0, 10.0, None, 11.0]}]},
            "events": {"dividends": {
                "a": {"amount": 0.5, "date": agora},
                "b": {"amount": 9.0, "date": agora - 400 * 24 * 60 * 60},
            }},
        }]}}
        cotacao = ler_resposta(dados)
        self.assertEqual(cotacao["preco"], "11.0")
        self.assertEqual(cotacao["variacao"], 10.0)
        self.assertEqual(cotacao["dividendos_12m"], "0.5")

    def test_calcula_a_carteira(self):
        linhas = [
            {"ativo": "petr4", "quantidade": 10, "valor": "300.00"},
            {"ativo": "PETR4", "quantidade": 0, "valor": "999.00"},
            {"ativo": "CDB", "quantidade": 0, "valor": "50.00"},
        ]
        carteira = montar_carteira(linhas, consultar=lambda _: {"preco": Decimal("40")})
        self.assertEqual(len(carteira), 1)
        self.assertEqual(carteira[0]["valor_atual"], Decimal("400"))
        self.assertEqual(carteira[0]["resultado"], Decimal("100.00"))


if __name__ == "__main__":
    unittest.main()
