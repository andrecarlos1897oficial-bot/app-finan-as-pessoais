"""Preço e dividendos de ações, FIIs e ETFs da B3, buscados no Yahoo Finance.

É um serviço gratuito e não oficial: os preços podem ter atraso e o endereço
pode mudar sem aviso. Por isso o último resultado fica salvo no banco.
"""

import json
import re
import time
from decimal import Decimal
from http.client import HTTPException
from urllib.request import Request, urlopen

import db as banco

ENDERECO = "https://query1.finance.yahoo.com/v8/finance/chart/{}.SA?range=1y&interval=1d&events=div"
VALIDADE = 15 * 60  # segundos antes de buscar o preço de novo
FORMATO_TICKER = re.compile(r"[A-Z]{4}[0-9]{1,2}")  # PETR4, MXRF11


def eh_ticker(texto):
    """Só textos como PETR4 são consultados. 'Tesouro Selic' não é."""
    return bool(FORMATO_TICKER.fullmatch(texto))


def baixar_json(ticker):
    pedido = Request(ENDERECO.format(ticker), headers={"User-Agent": "Mozilla/5.0"})
    with urlopen(pedido, timeout=5) as resposta:
        return json.load(resposta)


def ler_resposta(dados):
    """Pega do JSON só o que a tela usa."""
    resultado = dados["chart"]["result"][0]
    preco = resultado["meta"]["regularMarketPrice"]

    # O penúltimo fechamento é o do dia anterior
    fechamentos = [f for f in resultado["indicators"]["quote"][0]["close"] if f]
    anterior = fechamentos[-2] if len(fechamentos) > 1 else preco

    um_ano_atras = time.time() - 365 * 24 * 60 * 60
    proventos = resultado.get("events", {}).get("dividends", {}).values()
    dividendos = sum(p["amount"] for p in proventos if p["date"] >= um_ano_atras)

    return {
        "preco": str(round(preco, 2)),
        "variacao": round((preco / anterior - 1) * 100, 2),
        "dividendos_12m": str(round(dividendos, 2)),
    }


def buscar(ticker):
    """Devolve a cotação do ticker, ou None se nunca foi possível buscar."""
    salva = banco.obter_cotacao(ticker)
    if salva and time.time() - salva["salvo_em"] < VALIDADE:
        cotacao, salvo_em = json.loads(salva["dados"]), salva["salvo_em"]
    else:
        try:
            cotacao, salvo_em = ler_resposta(baixar_json(ticker)), time.time()
            banco.salvar_cotacao(ticker, json.dumps(cotacao), salvo_em)
        # Qualquer falha de rede ou resposta estranha cai aqui
        except (OSError, HTTPException, ValueError, KeyError, IndexError, TypeError,
                AttributeError, ArithmeticError):
            if not salva:
                return None
            cotacao, salvo_em = json.loads(salva["dados"]), salva["salvo_em"]

    return {
        "preco": Decimal(cotacao["preco"]),
        "variacao": cotacao["variacao"],
        "dividendos_12m": Decimal(cotacao["dividendos_12m"]),
        "salvo_em": salvo_em,
    }


def montar_carteira(linhas, consultar=buscar):
    """Junta os aportes de cada ticker e calcula quanto a posição vale hoje."""
    posicoes = {}
    for linha in linhas:
        ticker = linha["ativo"].strip().upper()
        if not eh_ticker(ticker):
            continue
        posicao = posicoes.setdefault(ticker, {"quantidade": 0, "investido": Decimal("0")})
        # Aporte sem quantidade fica fora da conta de ganho e perda
        if linha["quantidade"] > 0:
            posicao["quantidade"] += linha["quantidade"]
            posicao["investido"] += Decimal(linha["valor"])

    carteira = []
    for ticker, posicao in sorted(posicoes.items()):
        item = {"ticker": ticker, "quantidade": posicao["quantidade"], "cotacao": consultar(ticker)}
        if item["cotacao"] and posicao["quantidade"]:
            item["valor_atual"] = item["cotacao"]["preco"] * posicao["quantidade"]
            item["resultado"] = item["valor_atual"] - posicao["investido"]
        carteira.append(item)
    return carteira
