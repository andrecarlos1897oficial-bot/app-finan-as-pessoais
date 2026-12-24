"""Banco permanente na internet: Cloud Firestore (Firebase).

A chave da conta de serviço vem só da variável FIREBASE_CREDENTIALS, com o
conteúdo do arquivo JSON. Ela nunca deve ser salva na pasta do projeto.
"""

import json
import os

_cliente = None  # criado na primeira vez e reaproveitado


def ler_credenciais(texto):
    """Devolve os dados da chave, ou None se o texto não for uma chave válida."""
    try:
        dados = json.loads(texto)
        if all(dados.get(campo) for campo in ("project_id", "private_key", "client_email")):
            return dados
    except (ValueError, AttributeError):
        pass
    return None


def cliente():
    global _cliente
    if _cliente is None:
        # Importado aqui: quem usa só o SQLite não precisa da biblioteca
        from google.cloud import firestore
        from google.oauth2 import service_account

        dados = ler_credenciais(os.environ["FIREBASE_CREDENTIALS"])
        credenciais = service_account.Credentials.from_service_account_info(dados)
        _cliente = firestore.Client(project=dados["project_id"], credentials=credenciais)
    return _cliente


def inserir(tabela, dados):
    """Grava um registro e devolve o id criado."""
    documento = cliente().collection(tabela).document()
    documento.set(dados)
    return documento.id


def listar(tabela, prefixo_data=None):
    """Mais novos primeiro. O prefixo é 'AAAA' ou 'AAAA-MM'."""
    from google.cloud.firestore_v1.base_query import FieldFilter

    consulta = cliente().collection(tabela)
    if prefixo_data:
        # "~" vem depois de números, traços e dois-pontos: pega tudo do período
        consulta = consulta.where(filter=FieldFilter("criado_em", ">=", prefixo_data))
        consulta = consulta.where(filter=FieldFilter("criado_em", "<", prefixo_data + "~"))
    consulta = consulta.order_by("criado_em", direction="DESCENDING")
    return [documento.to_dict() for documento in consulta.stream()]


def obter_cotacao(ticker):
    documento = cliente().collection("cotacoes").document(ticker).get()
    return documento.to_dict() if documento.exists else None


def salvar_cotacao(ticker, dados, salvo_em):
    cliente().collection("cotacoes").document(ticker).set(
        {"dados": dados, "salvo_em": salvo_em})
