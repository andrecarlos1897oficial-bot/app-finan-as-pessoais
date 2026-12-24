"""Testes do prazo: cada lançamento é apagado 24 horas depois. Banco temporário."""
import unittest
from datetime import timedelta
from unittest import mock

from test_demo import Base, app, banco, db_firebase, sistema

CATEGORIA = sistema.CATEGORIAS_RECEITA[0]


def ha_horas(horas):
    return (sistema.agora() - timedelta(hours=horas)).strftime("%Y-%m-%d %H:%M:%S")


class PrazoDe24Horas(Base):
    def setUp(self):
        super().setUp()
        with app.app_context():
            for valor, data in (("111.00", ha_horas(25)), ("222.00", ha_horas(23))):
                banco.inserir("receitas", {"valor": valor, "categoria": CATEGORIA,
                                           "criado_em": data})

    def valores(self):
        with app.app_context():
            return sorted(linha["valor"] for linha in banco.listar("receitas"))

    def test_apaga_so_o_que_venceu_quando_o_dono_abre_o_app(self):
        self.enviar("/entrar", senha=app.config["SENHA"])
        self.client.get("/")
        self.assertEqual(self.valores(), ["222.00", "7777.00"])

    def test_quem_nao_entrou_nao_dispara_a_limpeza(self):
        self.client.get("/")
        self.assertEqual(len(self.valores()), 3)

    def test_rotina_diaria_apaga_sem_login(self):
        self.client.get("/limpar-demo")
        self.assertEqual(self.valores(), ["222.00", "7777.00"])

    def test_a_tela_avisa_o_prazo(self):
        self.enviar("/entrar", senha=app.config["SENHA"])
        self.assertIn("apagado 24 horas depois", self.texto("/"))


class PrazoNoFirebase(unittest.TestCase):
    def test_apaga_os_documentos_antigos(self):
        documento = mock.Mock()
        falso = mock.MagicMock()
        falso.collection().where().stream.return_value = [documento]
        with mock.patch.object(db_firebase, "_cliente", falso):
            db_firebase.apagar_antigos("receitas", "2026-01-01 00:00:00")
        documento.reference.delete.assert_called_once_with()
        filtro = falso.collection().where.call_args.kwargs["filter"]
        self.assertEqual((filtro.field_path, filtro.op_string), ("criado_em", "<"))


if __name__ == "__main__":
    unittest.main()
