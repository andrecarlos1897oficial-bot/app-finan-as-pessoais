"""Camada de acesso ao banco do app de finanças pessoais.

No computador usa SQLite. Com FIREBASE_CREDENTIALS definida, usa o Firestore
(db_firebase.py). Quem está no modo de teste usa um espaço separado, nunca os seus dados. Tudo que fala SQL vive aqui. As rotas do app.py só chamam estas funções.
Nível júnior: funções curtas, nomes claros, sem ORM e sem mágica.
"""

import glob
import os
import sqlite3
import time

from flask import current_app, g, has_request_context, session

import db_firebase
import demo
from utils import ErroValidacao, agora

ESQUEMA = """
CREATE TABLE IF NOT EXISTS receitas (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    valor TEXT NOT NULL,
    categoria TEXT NOT NULL,
    criado_em TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS despesas (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    valor TEXT NOT NULL,
    categoria TEXT NOT NULL,
    criado_em TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS investimentos (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    valor TEXT NOT NULL,
    categoria TEXT NOT NULL,
    ativo TEXT NOT NULL DEFAULT '',
    quantidade INTEGER NOT NULL DEFAULT 0,
    criado_em TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS metas (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    nome TEXT NOT NULL,
    valor_total TEXT NOT NULL,
    tipo TEXT NOT NULL,
    mensal TEXT NOT NULL DEFAULT '',
    concluida TEXT NOT NULL DEFAULT '',
    criado_em TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS aportes (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    meta_id TEXT NOT NULL,
    valor TEXT NOT NULL,
    criado_em TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS orcamentos (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    nome TEXT NOT NULL,
    valor TEXT NOT NULL,
    categoria TEXT NOT NULL,
    criado_em TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS cotacoes (
    ticker TEXT PRIMARY KEY,
    dados TEXT NOT NULL,
    salvo_em REAL NOT NULL
);

CREATE TABLE IF NOT EXISTS configuracoes (
    chave TEXT PRIMARY KEY,
    valor TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_receitas_data ON receitas (criado_em);
CREATE INDEX IF NOT EXISTS idx_despesas_data ON despesas (criado_em);
CREATE INDEX IF NOT EXISTS idx_investimentos_data ON investimentos (criado_em);
"""

# Tabelas que o app grava, com as colunas permitidas em cada uma.
COLUNAS = {
    "receitas": ("valor", "categoria", "criado_em"),
    "despesas": ("valor", "categoria", "criado_em"),
    "investimentos": ("valor", "categoria", "ativo", "quantidade", "criado_em"),
    "metas": ("nome", "valor_total", "tipo", "mensal", "concluida", "criado_em"),
    "aportes": ("meta_id", "valor", "criado_em"),  # dinheiro guardado em uma meta
    "orcamentos": ("nome", "valor", "categoria", "criado_em"),
}


def demo_atual():
    """Identificador do visitante em teste, ou None para o uso normal."""
    if has_request_context():
        return session.get("demo")
    return None


def arquivo_demo(demo_id):
    """No SQLite cada visitante tem o seu próprio arquivo."""
    pasta = os.path.dirname(current_app.config["DATABASE"]) or "."
    return os.path.join(pasta, f"demo_{demo_id}.sqlite")


def get_db():
    """Abre (uma vez por requisição) a conexão com o banco."""
    if "db" not in g:
        caminho = current_app.config["DATABASE"]
        if demo_atual():
            caminho = arquivo_demo(demo_atual())
        g.db = sqlite3.connect(caminho)
        g.db.row_factory = sqlite3.Row
        g.db.execute("PRAGMA foreign_keys = ON")
    return g.db


def fechar_db(_erro=None):
    db = g.pop("db", None)
    if db is not None:
        db.close()


def init_db():
    """Cria o schema se ainda não existir. Roda na inicialização do app."""
    db = get_db()
    db.executescript(ESQUEMA)

    # Bancos criados antes desta versão ainda não têm a coluna "quantidade"
    colunas = [c["name"] for c in db.execute("PRAGMA table_info(investimentos)")]
    if "quantidade" not in colunas:
        db.execute("ALTER TABLE investimentos ADD COLUMN quantidade INTEGER NOT NULL DEFAULT 0")

    # E os mais antigos não têm as colunas das metas mensais e concluídas
    colunas = [c["name"] for c in db.execute("PRAGMA table_info(metas)")]
    for coluna in ("mensal", "concluida"):
        if coluna not in colunas:
            db.execute("ALTER TABLE metas ADD COLUMN %s TEXT NOT NULL DEFAULT ''" % coluna)
    db.commit()


def usa_firebase():
    return bool(current_app.config.get("FIREBASE"))


def init_app(app):
    app.teardown_appcontext(fechar_db)


def inserir(tabela, dados):
    """Insere um registro e devolve o id criado."""
    if tabela not in COLUNAS:
        raise ValueError("Tabela desconhecida: %s" % tabela)

    if demo_atual() and sum(len(listar(t)) for t in COLUNAS) >= demo.MAXIMO_DE_LANCAMENTOS:
        raise ErroValidacao(
            f"No modo de teste o limite é de {demo.MAXIMO_DE_LANCAMENTOS} lançamentos.")

    colunas = [c for c in COLUNAS[tabela] if c in dados]
    if usa_firebase():
        return db_firebase.inserir(tabela, {c: dados[c] for c in colunas}, demo_atual())

    sql = "INSERT INTO %s (%s) VALUES (%s)" % (
        tabela,
        ", ".join(colunas),
        ", ".join("?" for _ in colunas),
    )
    db = get_db()
    cursor = db.execute(sql, [dados[c] for c in colunas])
    db.commit()
    return cursor.lastrowid


def listar(tabela, prefixo_data=None):
    """Lista registros, opcionalmente filtrados por 'AAAA' ou 'AAAA-MM'."""
    if tabela not in COLUNAS:
        raise ValueError("Tabela desconhecida: %s" % tabela)
    if usa_firebase():
        return db_firebase.listar(tabela, prefixo_data, demo_atual())

    sql = "SELECT * FROM %s" % tabela
    parametros = []
    if prefixo_data:
        sql += " WHERE criado_em LIKE ?"
        parametros.append(prefixo_data + "%")
    sql += " ORDER BY criado_em DESC, id DESC"
    return get_db().execute(sql, parametros).fetchall()


def obter(tabela, registro_id):
    """Um registro pelo id, ou None se não existir."""
    if tabela not in COLUNAS:
        raise ValueError("Tabela desconhecida: %s" % tabela)
    if usa_firebase():
        return db_firebase.obter(tabela, registro_id, demo_atual())
    sql = "SELECT * FROM %s WHERE id = ?" % tabela
    return get_db().execute(sql, (registro_id,)).fetchone()


def atualizar(tabela, registro_id, dados):
    """Muda as colunas enviadas. A data do lançamento não muda."""
    if tabela not in COLUNAS:
        raise ValueError("Tabela desconhecida: %s" % tabela)
    colunas = [c for c in COLUNAS[tabela] if c in dados and c != "criado_em"]
    if usa_firebase():
        return db_firebase.atualizar(
            tabela, registro_id, {c: dados[c] for c in colunas}, demo_atual())

    sql = "UPDATE %s SET %s WHERE id = ?" % (tabela, ", ".join(c + " = ?" for c in colunas))
    db = get_db()
    db.execute(sql, [dados[c] for c in colunas] + [registro_id])
    db.commit()


def excluir(tabela, registro_id):
    if tabela not in COLUNAS:
        raise ValueError("Tabela desconhecida: %s" % tabela)
    # Sem a meta, o que foi guardado nela não faz mais sentido
    if tabela == "metas":
        for aporte in listar("aportes"):
            if str(aporte["meta_id"]) == str(registro_id):
                excluir("aportes", str(aporte["id"]))
    if usa_firebase():
        return db_firebase.excluir(tabela, registro_id, demo_atual())
    db = get_db()
    db.execute("DELETE FROM %s WHERE id = ?" % tabela, (registro_id,))
    db.commit()


def apagar_vencidos(limite):
    """Apaga, sem volta, os lançamentos criados antes de 'AAAA-MM-DD HH:MM:SS'."""
    if usa_firebase():
        for tabela in COLUNAS:
            db_firebase.apagar_antigos(tabela, limite, demo_atual())
        return
    db = get_db()
    for tabela in COLUNAS:
        db.execute("DELETE FROM %s WHERE criado_em < ?" % tabela, (limite,))
    db.commit()


def obter_cotacao(ticker):
    """Última cotação salva do ticker, ou None."""
    if usa_firebase():
        return db_firebase.obter_cotacao(ticker, demo_atual())
    return get_db().execute(
        "SELECT dados, salvo_em FROM cotacoes WHERE ticker = ?", (ticker,)
    ).fetchone()


def salvar_cotacao(ticker, dados, salvo_em):
    if usa_firebase():
        return db_firebase.salvar_cotacao(ticker, dados, salvo_em, demo_atual())
    db = get_db()
    db.execute(
        "INSERT OR REPLACE INTO cotacoes (ticker, dados, salvo_em) VALUES (?, ?, ?)",
        (ticker, dados, salvo_em),
    )
    db.commit()


# ---------- Espaços do modo de teste ----------

def criar_demo(demo_id):
    if usa_firebase():
        return db_firebase.criar_demo(demo_id, time.time())
    db = sqlite3.connect(arquivo_demo(demo_id))
    db.executescript(ESQUEMA)
    db.close()


def existe_demo(demo_id):
    if usa_firebase():
        return db_firebase.existe_demo(demo_id)
    return os.path.exists(arquivo_demo(demo_id))


def listar_demos():
    """Identificadores de todos os espaços de teste que existem."""
    if usa_firebase():
        return db_firebase.listar_demos()
    nomes = glob.glob(os.path.join(glob.escape(os.path.dirname(arquivo_demo("x"))), "demo_*.sqlite"))
    return [os.path.basename(n)[len("demo_"):-len(".sqlite")] for n in nomes]


def apagar_demo(demo_id):
    """Apaga o espaço de teste e tudo o que há nele."""
    if usa_firebase():
        return db_firebase.apagar_demo(demo_id)
    try:
        os.remove(arquivo_demo(demo_id))
    except FileNotFoundError:
        pass


def agora_iso():
    return agora().strftime("%Y-%m-%d %H:%M:%S")
