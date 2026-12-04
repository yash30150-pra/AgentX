import unittest

from app.core.database import database_connect_args


class TestDatabaseGuard(unittest.TestCase):
    def test_test_mode_accepts_only_exact_local_target(self):
        good = "postgresql+psycopg://agentx_test:password@127.0.0.1:5433/agentx_test"
        self.assertEqual(database_connect_args(good, "test"), {"sslmode": "disable"})
        for url in (good.replace("127.0.0.1", "example.com"), good.replace("5433", "5432"), good.replace("/agentx_test", "/production"), good + "?host=example.com", good + "?service=production"):
            with self.subTest(url=url), self.assertRaises(ValueError):
                database_connect_args(url, "test")
        self.assertEqual(database_connect_args(good, "development"), {"sslmode": "require"})

    def test_production_and_unrecognized_modes_require_tls(self):
        url = "postgresql+psycopg://example:password@127.0.0.1:6543/disposable"
        for mode in ("production", "smoke", "staging", ""):
            with self.subTest(mode=mode):
                self.assertEqual(database_connect_args(url, mode), {"sslmode": "require"})
