import csv
import io
import os
import tempfile
import unittest

# Banco temporário: precisa ser definido antes de importar o app.
os.environ.setdefault("FINANCAS_DB", os.path.join(tempfile.mkdtemp(), "teste.sqlite"))

import db as banco
from app import app

app.config["SENHA"] = ""  # ignora a senha definida no computador
app.config["FIREBASE"] = ""  # os testes nunca usam o banco real
from utils import proteger_celula_csv


class ProtecaoFormulaCsvTest(unittest.TestCase):
    def test_protege_prefixos_de_formula(self):
        for prefixo in ("=", "+", "-", "@"):
            with self.subTest(prefixo=prefixo):
                texto = prefixo + "1+1"
                self.assertEqual(proteger_celula_csv(texto), "'" + texto)

    def test_protege_formula_apos_espacos_e_controles(self):
        for prefixo in ("  =", "\t+", "\r\n-", "\x00@", "\x01  ="):
            with self.subTest(prefixo=repr(prefixo)):
                texto = prefixo + "1+1"
                self.assertEqual(proteger_celula_csv(texto), "'" + texto)

    def test_preserva_texto_comum(self):
        self.assertEqual(proteger_celula_csv("Salário mensal"), "Salário mensal")
        self.assertEqual(proteger_celula_csv(""), "")

    def test_exportacao_protege_campos_textuais_no_banco_temporario(self):
        with tempfile.TemporaryDirectory() as diretorio:
            banco_anterior = app.config["DATABASE"]
            self.addCleanup(app.config.update, DATABASE=banco_anterior)
            app.config["DATABASE"] = os.path.join(diretorio, "test.sqlite")
            # Datas inventadas: aqui o prazo de 24 horas não interessa
            self.addCleanup(app.config.update, APAGAR_APOS_PRAZO=True)
            app.config["APAGAR_APOS_PRAZO"] = False
            with app.app_context():
                banco.init_db()
                banco.inserir("investimentos", {
                    "valor": "12.50",
                    "categoria": "\t=1+1",
                    "ativo": "  +CMD",
                    "criado_em": "\x00@date",
                })
                banco.inserir("metas", {
                    "nome": "\r\n-1+1",
                    "valor_total": "20.00",
                    "tipo": "Viagem",
                    "criado_em": "2026-01-01 10:00:00",
                })

            resposta = app.test_client().get("/exportar/csv")
            conteudo = resposta.get_data(as_text=True).lstrip("\ufeff")
            linhas = list(csv.reader(io.StringIO(conteudo), delimiter=";"))

            self.assertEqual(linhas[1], [
                "investimento", "'  +CMD", "'\t=1+1", "12,50", "'\x00@date",
            ])
            self.assertEqual(linhas[2], [
                "meta", "'\r\n-1+1", "Viagem", "20,00", "2026-01-01 10:00:00",
            ])


if __name__ == "__main__":
    unittest.main()
