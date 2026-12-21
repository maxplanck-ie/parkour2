import ast
from pathlib import Path

from django.test import SimpleTestCase

BACKEND = Path(__file__).resolve().parents[2]
# Modules that follow the live schema. A migration runs against the schema of its own
# point in history, so it must carry the SQL it needs inline instead of importing these.
LIVE_SQL_MODULES = {"common.sql", "common.mviews"}


def _live_imports(path):
    found = []
    for node in ast.walk(ast.parse(path.read_text())):
        if isinstance(node, ast.ImportFrom) and node.module in LIVE_SQL_MODULES:
            found.append(node.module)
        elif isinstance(node, ast.Import):
            found += [a.name for a in node.names if a.name in LIVE_SQL_MODULES]
    return found


class MigrationsDoNotImportLiveSqlTests(SimpleTestCase):
    def test_migrations_carry_their_own_sql(self):
        offenders = {
            str(path.relative_to(BACKEND)): mods
            for path in sorted(BACKEND.glob("*/migrations/*.py"))
            if (mods := _live_imports(path))
        }
        self.assertEqual(
            offenders,
            {},
            "Migrations must inline their SQL: common.sql changes every release, "
            "and replaying history (make db-migras) breaks when a migration reads it.",
        )
