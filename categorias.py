"""Listas fixas usadas pelo app.

O navegador mostra estas opções e o servidor confere se a escolhida está aqui.
Para criar uma categoria nova, basta escrever o nome na lista certa.
"""

CATEGORIAS_RECEITA = [
    "Salário", "Transferência PIX", "Amigo", "Família", "Freelance",
    "Empréstimo", "Reembolso", "Presente", "Dividendos", "Venda Online",
    "Restituição de IR",
]

CATEGORIAS_DESPESA = [
    "Restaurante", "Mercado", "Moradia/Contas", "Transporte", "Combustível",
    "Público", "Saúde", "Educação", "Vestuário", "Lazer", "Pets", "Presentes", "Viagem", "Manutenção",
]

CATEGORIAS_INVESTIMENTO = [
    "Ações", "CDB/RDB", "FIIs", "Tesouro Direto", "Previdência Privada",
    "ETFs", "Investimento Exterior", "Renda Fixa", "Commodities", "Imóveis",
    "Negócios", "Ativos Alternativos",
]

TIPOS_META = [
    "Casa Própria", "Viagem dos Sonhos", "Comprar Carro", "Educação/Filhos",
    "Casamento", "Aposentadoria", "Investir em Negócio", "Fundo de Emergência",
    "Formação/Cursos", "Mascote", "Doação", "Outros",
]

CATEGORIAS_ORCAMENTO = [
    "Mercado", "Restaurante", "Transporte/Combustível", "Contas/Moradia",
    "Saúde", "Educação", "Lazer", "Vestuário", "Pets", "Presentes", "Viagem",
    "Manutenção",
]

# Os cinco módulos do hexágono que guardam lançamentos.
# id        -> nome da cor no CSS (classe "cor-entradas", por exemplo)
# tipo      -> nome que aparece no endereço: /extratos/receitas
# tabela    -> tabela do banco de dados
# campo_... -> de qual coluna da tabela vem cada informação da tela
MODULOS = [
    {
        "id": "entradas", "tipo": "receitas", "tabela": "receitas",
        "numero": "01", "titulo": "Entradas", "etiqueta": "Entrada",
        "subtitulo": "Todas as receitas registradas no período",
        "campo_titulo": "categoria", "campo_subtitulo": None, "campo_valor": "valor",
        "rota_novo": "nova_receita", "rotulo_novo": "Nova entrada",
    },
    {
        "id": "saidas", "tipo": "despesas", "tabela": "despesas",
        "numero": "02", "titulo": "Saídas", "etiqueta": "Saída",
        "subtitulo": "Todas as despesas registradas no período",
        "campo_titulo": "categoria", "campo_subtitulo": None, "campo_valor": "valor",
        "rota_novo": "nova_despesa", "rotulo_novo": "Nova saída",
    },
    {
        "id": "investimentos", "tipo": "reservas", "tabela": "investimentos",
        "numero": "03", "titulo": "Investimentos", "etiqueta": "Investimento",
        "subtitulo": "Todos os aportes e reservas do período",
        "campo_titulo": "categoria", "campo_subtitulo": "ativo", "campo_valor": "valor",
        "rota_novo": "novo_investimento", "rotulo_novo": "Novo investimento",
    },
    {
        "id": "metas", "tipo": "metas", "tabela": "metas",
        "numero": "04", "titulo": "Metas", "etiqueta": "Meta",
        "subtitulo": "Todos os seus objetivos financeiros",
        "campo_titulo": "nome", "campo_subtitulo": "tipo", "campo_valor": "valor_total",
        "rota_novo": "nova_meta", "rotulo_novo": "Nova meta",
    },
    {
        "id": "orcamentos", "tipo": "orcamentos", "tabela": "orcamentos",
        "numero": "05", "titulo": "Orçamentos", "etiqueta": "Orçamento",
        "subtitulo": "Todos os limites planejados por categoria",
        "campo_titulo": "nome", "campo_subtitulo": "categoria", "campo_valor": "valor",
        "rota_novo": "novo_orcamento", "rotulo_novo": "Novo orçamento",
    },
]
