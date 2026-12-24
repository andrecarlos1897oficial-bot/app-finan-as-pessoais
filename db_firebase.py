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


def raiz(demo_id=None):
    """Onde ficam as coleções: na raiz (você) ou em demo/<id> (visitante)."""
    if demo_id:
        return cliente().collection("demo").document(demo_id)
    return cliente()


def inserir(tabela, dados, demo_id=None):
    """Grava um registro e devolve o id criado."""
    documento = raiz(demo_id).collection(tabela).document()
    documento.set(dados)
    return documento.id


def listar(tabela, prefixo_data=None, demo_id=None):
    """Mais novos primeiro. O prefixo é 'AAAA' ou 'AAAA-MM'."""
    from google.cloud.firestore_v1.base_query import FieldFilter

    consulta = raiz(demo_id).collection(tabela)
    if prefixo_data:
        # "~" vem depois de números, traços e dois-pontos: pega tudo do período
        consulta = consulta.where(filter=FieldFilter("criado_em", ">=", prefixo_data))
        consulta = consulta.where(filter=FieldFilter("criado_em", "<", prefixo_data + "~"))
    consulta = consulta.order_by("criado_em", direction="DESCENDING")
    return [{**documento.to_dict(), "id": documento.id} for documento in consulta.stream()]


def obter(tabela, registro_id, demo_id=None):
    documento = raiz(demo_id).collection(tabela).document(registro_id).get()
    return {**documento.to_dict(), "id": documento.id} if documento.exists else None


def atualizar(tabela, registro_id, dados, demo_id=None):
    raiz(demo_id).collection(tabela).document(registro_id).update(dados)


def excluir(tabela, registro_id, demo_id=None):
    raiz(demo_id).collection(tabela).document(registro_id).delete()


def apagar_antigos(tabela, limite, demo_id=None):
    """Apaga os documentos criados antes do limite."""
    from google.cloud.firestore_v1.base_query import FieldFilter

    consulta = raiz(demo_id).collection(tabela)
    for documento in consulta.where(filter=FieldFilter("criado_em", "<", limite)).stream():
        documento.reference.delete()


def obter_cotacao(ticker, demo_id=None):
    documento = raiz(demo_id).collection("cotacoes").document(ticker).get()
    return documento.to_dict() if documento.exists else None


def salvar_cotacao(ticker, dados, salvo_em, demo_id=None):
    raiz(demo_id).collection("cotacoes").document(ticker).set(
        {"dados": dados, "salvo_em": salvo_em})


# ---------- Espaços do modo de teste ----------

def criar_demo(demo_id, criado_em):
    raiz(demo_id).set({"criado_em": criado_em})


def existe_demo(demo_id):
    return raiz(demo_id).get().exists


def listar_demos():
    return [documento.id for documento in cliente().collection("demo").list_documents()]


def apagar_demo(demo_id):
    """recursive_delete apaga o documento e as coleções dentro dele."""
    cliente().recursive_delete(raiz(demo_id))
