"""Contas das metas: quanto já foi guardado e quando a meta deve ser alcançada.

Só faz contas, sem Flask e sem banco, por isso é fácil de testar.
"""

from datetime import date
from decimal import ROUND_UP, Decimal

ZERO = Decimal("0")


def mensal_para(falta, meses):
    """Quanto guardar por mês para juntar o que falta. Arredonda para cima."""
    return (falta / meses).quantize(Decimal("0.01"), rounding=ROUND_UP)


def meses_para(falta, mensal):
    """Quantos meses faltam guardando 'mensal' por mês."""
    return int((falta / mensal).to_integral_value(rounding=ROUND_UP))


def somar_meses(hoje, meses):
    """'MM/AAAA' daqui a alguns meses, contando o mês atual como o primeiro."""
    indice = hoje.year * 12 + hoje.month - 1 + meses - 1
    return f"{indice % 12 + 1:02d}/{indice // 12}"


def montar_meta(meta, aportes, hoje):
    alvo = Decimal(meta["valor_total"])
    do_mes = hoje.strftime("%Y-%m")
    meus = [a for a in aportes if str(a["meta_id"]) == str(meta["id"])]
    guardado = sum((Decimal(a["valor"]) for a in meus), ZERO)
    no_mes = sum((Decimal(a["valor"]) for a in meus if a["criado_em"].startswith(do_mes)), ZERO)
    falta = max(alvo - guardado, ZERO)
    mensal = Decimal(dict(meta).get("mensal") or "0")
    usado = int(guardado * 100 / alvo) if alvo else 0

    if not falta:
        situacao = "concluida"
    elif mensal and no_mes >= mensal:
        situacao = "mes_ok"
    else:
        situacao = "pendente"

    meses = meses_para(falta, mensal) if mensal and falta else 0
    return {
        "id": meta["id"], "nome": meta["nome"], "tipo": meta["tipo"],
        "alvo": alvo, "guardado": guardado, "falta": falta,
        "usado": usado, "largura": min(usado, 100),
        "mensal": mensal, "no_mes": no_mes,
        "falta_no_mes": min(max(mensal - no_mes, ZERO), falta),
        "meses": meses,
        "previsao": somar_meses(hoje, meses) if meses and meses <= 1200 else "",
        "aportes": meus,
        "situacao": situacao,
        # a pessoa já viu os parabéns e a meta foi para a área de concluídas
        "arquivada": bool(dict(meta).get("concluida")),
    }


def montar_metas(metas, aportes, hoje=None):
    """Um cartão por meta e os totais de todas."""
    hoje = hoje or date.today()
    cartoes = [montar_meta(meta, aportes, hoje) for meta in metas]
    cartoes.sort(key=lambda c: (c["situacao"] == "concluida", -c["usado"]))  # concluídas no fim

    alvo = sum((c["alvo"] for c in cartoes), ZERO)
    guardado = sum((min(c["guardado"], c["alvo"]) for c in cartoes), ZERO)
    usado = int(guardado * 100 / alvo) if alvo else 0
    return {
        "cartoes": [c for c in cartoes if not c["arquivada"]],
        "concluidas": [c for c in cartoes if c["arquivada"]],
        "alvo": alvo,
        "guardado": guardado,
        "falta": alvo - guardado,
        "usado": usado,
        "largura": usado,
        "por_mes": sum((c["mensal"] for c in cartoes if c["falta"]), ZERO),
        "falta_no_mes": sum((c["falta_no_mes"] for c in cartoes), ZERO),
    }
