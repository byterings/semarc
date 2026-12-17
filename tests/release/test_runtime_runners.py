import tempfile
import unittest
from pathlib import Path

from scripts import e2e_runtime, project_tests
from tests.support import ROOT


class RuntimeRunnerTests(unittest.TestCase):
    def test_only_database_requirements_skip_a_matrix_case(self):
        with tempfile.TemporaryDirectory() as tmp:
            ok, reason = e2e_runtime.run_case(
                ROOT / "examples/ecommerce.sem", "php", "sqlite", False, False, Path(tmp)
            )
            self.assertIsNone(ok)
            self.assertIn("requires database.mysql", reason)

    def test_invalid_specification_fails_both_runners(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            source = root / "invalid.sem"
            source.write_text("PROJECT Invalid\nUSE auth.jwt\nUSE auth.jwt\n", encoding="utf-8")
            success, message = project_tests.run(source, "php", root, False)
            self.assertIs(success, False, message)
            success, message = e2e_runtime.run_case(source, "php", "sqlite", False, False, root)
            self.assertIs(success, False, message)
