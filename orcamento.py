"""Contas do orçamento: quanto de cada limite já foi gasto.

Só faz contas, sem Flask e sem banco, por isso é fácil de testar.
"""

from decimal import Decimal

ALERTA = 80  # a partir desta porcentagem o app avisa

# Quando o nome do orçamento é diferente do nome da despesa.
# Os que não aparecem aqui usam o mesmo nome nos dois.
DESPESAS_DO_ORCAMENTO = {
    "Transporte/Combustível": ("Transporte", "Combustível", "Público"),
    "Contas/Moradia": ("Moradia/Contas",),
}


def categoria_do_orcamento(categoria_da_despesa):
    """Ex.: 'Combustível' -> 'Transporte/Combustível'."""
    for orcamento, despesas in DESPESAS_DO_ORCAMENTO.items():
        if categoria_da_despesa in despesas:
            return orcamento
    return categoria_da_despesa


def calcular(limite, gasto):
    """Restante, porcentagem usada e situação de um limite."""
    usado = int(gasto * 100 / limite) if limite else 0
    if gasto > limite:
        situacao = "estourado"
    elif usado >= ALERTA:
        situacao = "atencao"
    else:
        situacao = "ok"
    return {
        "limite": limite,
        "gasto": gasto,
        "restante": limite - gasto,
        "excesso": max(gasto - limite, Decimal("0")),
        "usado": usado,
        "largura": min(usado, 100),  # a barra não passa do fim
        "situacao": situacao,
    }


def somar_por_categoria(linhas, nome_da_categoria=lambda nome: nome):
    somas = {}
    for linha in linhas:
        nome = nome_da_categoria(linha["categoria"])
        somas[nome] = somas.get(nome, Decimal("0")) + Decimal(linha["valor"])
    return somas


def despesas_de(categoria):
    """Categorias de despesa que contam para um orçamento."""
    return DESPESAS_DO_ORCAMENTO.get(categoria, (categoria,))


def montar_orcamentos(orcamentos, despesas, receitas, categorias):
    """Um cartão para cada categoria (com ou sem limite) e os totais do mês."""
    zero = Decimal("0")
    limites = somar_por_categoria(orcamentos)
    gastos = somar_por_categoria(despesas, categoria_do_orcamento)

    cartoes = []
    # A lista fixa e mais alguma categoria antiga que ainda esteja no banco
    for categoria in list(dict.fromkeys(list(categorias) + list(limites) + list(gastos))):
        limite = limites.get(categoria, zero)
        cartao = calcular(limite, gastos.get(categoria, zero))
        if not limite:
            cartao["situacao"] = "sem"
        cartao["categoria"] = categoria
        cartao["tipos_de_despesa"] = despesas_de(categoria)
        cartao["despesas"] = [
            linha for linha in despesas
            if categoria_do_orcamento(linha["categoria"]) == categoria
        ]
        cartoes.append(cartao)
    # Primeiro quem tem limite (os mais usados), depois quem só tem gasto
    cartoes.sort(key=lambda c: (bool(c["limite"]), c["usado"], c["gasto"]), reverse=True)

    renda = sum((Decimal(linha["valor"]) for linha in receitas), zero)
    planejado = sum(limites.values(), zero)
    gasto_planejado = sum((c["gasto"] for c in cartoes if c["limite"]), zero)
    return {
        "cartoes": cartoes,
        "total": calcular(planejado, gasto_planejado),
        "renda": renda,
        "gasto": sum(gastos.values(), zero),  # inclui o que não tem limite
        "a_planejar": renda - planejado,
    }
