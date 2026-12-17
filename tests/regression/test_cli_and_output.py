import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from semarc.compiler.passes.generation_pass import GenerationBlockedError
from semarc.generator.output_directory import OutputDirectory, OutputDirectoryError
from tests.support import ROOT, compile_source
from semarc.validator.validator import SemanticValidationError


SOURCE = """PROJECT CliDemo

DATABASE MYSQL

MODEL Post
    title STRING

ROUTE GET /posts
"""


class TargetSelectionTests(unittest.TestCase):
    def test_unimplemented_source_target_is_rejected(self):
        for target in ["LARAVEL", "NODE", "DJANGO"]:
            with self.subTest(target=target), tempfile.TemporaryDirectory() as tmpdir:
                source = SOURCE.replace("DATABASE MYSQL", f"TARGET {target}\n\nDATABASE MYSQL")
                with self.assertRaises(SemanticValidationError) as raised:
                    compile_source(source, tmpdir, None, generate=False)
                self.assertIn(f"Unsupported target profile: {target}", str(raised.exception))
                self.assertIn("available: FASTAPI, NESTJS, PHP", str(raised.exception))

    def test_unimplemented_target_override_is_rejected(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            with self.assertRaises(SemanticValidationError) as raised:
                compile_source(SOURCE, tmpdir, "laravel", generate=False)
            self.assertIn("Unsupported target profile: LARAVEL", str(raised.exception))


class OutputDirectoryTests(unittest.TestCase):
    def test_foreign_non_empty_directory_is_not_deleted(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            output = Path(tmpdir) / "existing"
            output.mkdir()
            keep = output / "notes.txt"
            keep.write_text("user data", encoding="utf-8")

            with self.assertRaises(OutputDirectoryError):
                OutputDirectory().prepare(output)
            self.assertTrue(keep.exists())

    def test_unrelated_report_and_invalid_manifest_do_not_authorize_deletion(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            output = Path(tmpdir)
            report = output / "architecture_report.json"
            report.write_text("{}", encoding="utf-8")
            for content in ["{}", "null", "broken"]:
                (output / "generator_manifest.json").write_text(content, encoding="utf-8")
                with self.assertRaises(OutputDirectoryError):
                    OutputDirectory().prepare(output)
                self.assertTrue(report.exists())

    def test_force_refuses_output_symlink(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            root = Path(tmpdir)
            target = root / "data"
            target.mkdir()
            keep = target / "notes"
            keep.touch()
            link = root / "out"
            try:
                link.symlink_to(target, target_is_directory=True)
            except OSError as error:
                self.skipTest(str(error))
            with self.assertRaises(OutputDirectoryError):
                OutputDirectory().prepare(link, force=True)
            self.assertTrue(keep.exists())

    def test_force_replaces_foreign_directory(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            output = Path(tmpdir) / "existing"
            output.mkdir()
            (output / "notes.txt").write_text("user data", encoding="utf-8")

            OutputDirectory().prepare(output, force=True)
            self.assertEqual(list(output.iterdir()), [])

    def test_regeneration_removes_stale_files_from_previous_target(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            first = compile_source(SOURCE, tmpdir, "nestjs", generate=True)
            output = Path(first.output_dir)
            self.assertTrue((output / "package.json").exists())

            compile_source(SOURCE, tmpdir, "php", generate=True)
            self.assertFalse((output / "package.json").exists())
            self.assertFalse((output / "src").exists())
            self.assertTrue((output / "routes.php").exists())

    def test_cli_writes_to_requested_output_directory(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            source = Path(tmpdir) / "app.sem"
            source.write_text(SOURCE, encoding="utf-8")
            output = Path(tmpdir) / "generated"

            result = subprocess.run(
                [sys.executable, str(ROOT / "main.py"), str(source), "--output", str(output), "--target", "fastapi"],
                cwd=tmpdir,
                capture_output=True,
                text=True,
                check=False,
            )

            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            manifest = json.loads((output / "generator_manifest.json").read_text(encoding="utf-8"))
            self.assertEqual(manifest["generator"], "fastapi")


class SemarcCommandTests(unittest.TestCase):
    def run_cli(self, *arguments: str, cwd: str | None = None) -> subprocess.CompletedProcess:
        return subprocess.run(
            [sys.executable, "-m", "semarc", *arguments],
            cwd=cwd,
            env={**os.environ, "PYTHONPATH": str(ROOT)},
            capture_output=True,
            text=True,
            check=False,
        )

    def test_version_matches_compiler_and_package_metadata(self):
        from semarc.compiler.version import SEMARC_VERSION

        result = self.run_cli("version")
        self.assertEqual(result.stdout.strip(), f"semarc {SEMARC_VERSION}")
        pyproject = (ROOT / "pyproject.toml").read_text(encoding="utf-8")
        self.assertIn('version = { attr = "semarc.compiler.version.SEMARC_VERSION" }', pyproject)

    def test_targets_lists_every_generator(self):
        result = self.run_cli("targets")
        self.assertEqual([line.split()[0] for line in result.stdout.splitlines()], ["fastapi", "nestjs", "php"])

    def test_check_reports_session_and_role_restrictions(self):
        result = self.run_cli("check", str(ROOT / "tests/fixtures/edge_session.sem"))
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("Auth: SESSION on model User", result.stdout)
        self.assertIn("(roles: admin)", result.stdout)

    def test_modules_distinguishes_runtime_from_metadata(self):
        result = self.run_cli("modules")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertRegex(result.stdout, r"payment\.razorpay\s+Metadata only")
        self.assertRegex(result.stdout, r"auth\.roles\s+Route roles")
        self.assertIn("AUTH SESSION", result.stdout)

    def test_profiles_shows_inheritance(self):
        result = self.run_cli("profiles")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("extends ECOMMERCE", result.stdout)

    def test_doctor_checks_installation_without_docker(self):
        result = self.run_cli("doctor")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("3 targets", result.stdout)

    def test_doctor_requires_docker_only_when_requested(self):
        from unittest.mock import patch
        from semarc.compiler.doctor import doctor

        with patch("semarc.compiler.doctor.shutil.which", return_value=None), patch("builtins.print"):
            self.assertEqual(doctor(require_docker=True), 1)

    def test_check_prints_planned_api_without_generating(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            source = Path(tmpdir) / "app.sem"
            source.write_text(SOURCE + "\nAUTH JWT\nROUTE PATCH /posts/{id}\n", encoding="utf-8")
            result = self.run_cli("check", str(source), cwd=tmpdir)
            self.assertEqual(result.returncode, 0, result.stdout)
            self.assertIn("Project CliDemo", result.stdout)
            self.assertIn("PATCH  /posts/{id}", result.stdout)
            self.assertFalse((Path(tmpdir) / "output").exists())

    def test_check_fails_on_diagnostic_errors(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            source = Path(tmpdir) / "app.sem"
            source.write_text(SOURCE + "\nAUTH JWT\nAUTH SESSION\n", encoding="utf-8")
            result = self.run_cli("check", str(source))
            self.assertEqual(result.returncode, 1)
            self.assertIn("error AUTH002", result.stdout)

    def test_init_writes_starters_that_compile_for_every_target(self):
        from tests.support import GeneratorValidationSuite, compile_file

        for starter in ["blank", "blog", "shop"]:
            with self.subTest(starter=starter), tempfile.TemporaryDirectory() as tmpdir:
                result = self.run_cli("init", f"my-{starter}", "--starter", starter, "--database", "postgresql", cwd=tmpdir)
                self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                spec = Path(tmpdir) / f"my-{starter}.sem"
                self.assertIn(f"PROJECT My{starter.title()}", spec.read_text(encoding="utf-8"))
                for target in ["php", "fastapi", "nestjs"]:
                    context = compile_file(spec, Path(tmpdir) / target, target)
                    GeneratorValidationSuite().validate(context, target)

    def test_init_refuses_to_overwrite(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            self.assertEqual(self.run_cli("init", "app", cwd=tmpdir).returncode, 0)
            second = self.run_cli("init", "app", cwd=tmpdir)
            self.assertEqual(second.returncode, 1)
            self.assertIn("already exists", second.stdout)

    def test_force_cannot_clear_source_or_working_directory(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            root = Path(tmpdir)
            source = root / "specs" / "app.sem"
            source.parent.mkdir()
            source.write_text(SOURCE, encoding="utf-8")
            for output in [source.parent, root]:
                result = self.run_cli("build", str(source), "--output", str(output), "--force", cwd=tmpdir)
                self.assertEqual(result.returncode, 1)
                self.assertIn("[Output Error]", result.stdout)
                self.assertEqual(source.read_text(encoding="utf-8"), SOURCE)

    def test_module_paths_are_package_relative(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            result = self.run_cli("build", str(ROOT / "tests/fixtures/edge_session.sem"), cwd=tmpdir)
            self.assertEqual(result.returncode, 0, result.stderr)
            report = json.loads((Path(tmpdir) / "output/architecture_report.json").read_text(encoding="utf-8"))
            paths = [item["source_path"] for item in report["modules"]]
            self.assertIn("stdlib/auth/roles/module.yaml", paths)
            self.assertTrue(all(path.startswith("stdlib/") for path in paths))

    def test_build_generates_like_main(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            source = Path(tmpdir) / "app.sem"
            source.write_text(SOURCE, encoding="utf-8")
            result = self.run_cli("build", str(source), "--output", str(Path(tmpdir) / "out"), "--target", "nestjs")
            self.assertEqual(result.returncode, 0, result.stdout)
            self.assertTrue((Path(tmpdir) / "out" / "package.json").exists())


class DiagnosticBlockingTests(unittest.TestCase):
    def test_diagnostic_errors_block_generation(self):
        source = SOURCE + "\nAUTH JWT\nAUTH SESSION\n"
        with tempfile.TemporaryDirectory() as tmpdir:
            with self.assertRaises(GenerationBlockedError) as raised:
                compile_source(source, tmpdir, "php", generate=True)
            self.assertIn("AUTH002", str(raised.exception))
            self.assertFalse((Path(tmpdir) / "out").exists())


class PackageNameTests(unittest.TestCase):
    def test_nestjs_package_name_is_kebab_case(self):
        source = SOURCE.replace("PROJECT CliDemo", "PROJECT BlogAPI")
        with tempfile.TemporaryDirectory() as tmpdir:
            context = compile_source(source, tmpdir, "nestjs", generate=True)
            package = json.loads((Path(context.output_dir) / "package.json").read_text(encoding="utf-8"))
            self.assertEqual(package["name"], "blog-api")


if __name__ == "__main__":
    unittest.main()
