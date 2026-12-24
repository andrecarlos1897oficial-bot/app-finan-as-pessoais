"""Regras do modo de teste: quem não tem senha experimenta o app sem ver seus dados.

Cada visitante ganha um espaço separado no banco, apagado depois de 24 horas.
O identificador do espaço já leva o horário em que ele vence.
"""

import re
import secrets
import time

DURACAO = 24 * 60 * 60  # segundos
MAXIMO_DE_LANCAMENTOS = 30  # por visitante
MAXIMO_DE_VISITANTES = 100  # ao mesmo tempo
MAXIMO_POR_ENDERECO = 3  # testes novos por hora

FORMATO = re.compile(r"([0-9]{10})-[0-9a-f]{32}")


def novo_id():
    return f"{int(time.time()) + DURACAO}-{secrets.token_hex(16)}"


def vencido(demo_id):
    """Identificador fora do formato também conta como vencido."""
    partes = FORMATO.fullmatch(demo_id or "")
    return not partes or int(partes[1]) <= time.time()
