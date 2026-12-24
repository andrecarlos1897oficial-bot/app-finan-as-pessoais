"""O app deve usar o horário de Brasília em qualquer servidor."""
import unittest
from datetime import datetime, timedelta, timezone

from utils import agora


class TesteHorario(unittest.TestCase):
    def test_usa_utc_menos_tres(self):
        self.assertEqual(agora().utcoffset(), timedelta(hours=-3))
        brasilia = datetime.now(timezone.utc) - timedelta(hours=3)
        diferenca = agora().replace(tzinfo=None) - brasilia.replace(tzinfo=None)
        self.assertLess(abs(diferenca), timedelta(seconds=5))


if __name__ == "__main__":
    unittest.main()
