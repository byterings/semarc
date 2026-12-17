"""Command line interface for SEMARC.

    semarc init NAME [--starter blank|blog|shop] [--target T] [--database D]
    semarc build app.sem [--target T] [--output DIR] [--force] [--debug]
    semarc check app.sem [--target T]
    semarc doctor [--docker]
    semarc modules
    semarc profiles
    semarc targets
    semarc version

`python3 main.py app.sem [options]` remains available and behaves like `semarc build`.
"""
import argparse
import re
from pathlib import Path

from semarc.architecture.contracts import ContractError
from semarc.compiler.context import CompilerContext
from semarc.compiler.contracts import CompilerContractError
from semarc.compiler.passes.generation_pass import GenerationBlockedError
from semarc.compiler.pipeline import compile_semantic_file
from semarc.compiler.version import SEMARC_VERSION
from semarc.generator.utils.inflector import pascal_case
from semarc.generator.output_directory import OutputDirectoryError
from semarc.parser.parser import ParserError
from semarc.validator.validator import SemanticValidationError

STARTERS = {path.stem: path for path in (Path(__file__).resolve().parents[1] / "starters").glob("*.sem")}

COMPILER_ERRORS = {
    ParserError: "Parse error: {error}",
    SemanticValidationError: "{error}",
    CompilerContractError: "[Contract Error]\n{error}",
    ContractError: "[Generation Contract Error]\n{error}",
    GenerationBlockedError: "[Generation Blocked]\n{error}",
    OutputDirectoryError: "[Output Error]\n{error}",
}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="semarc", description="Compile semantic architecture into runnable backend projects.")
    commands = parser.add_subparsers(dest="command", required=True)

    init = commands.add_parser("init", help="Write a starter .sem specification")
    init.add_argument("name", help="Project name, for example my-api (writes my-api.sem)")
    init.add_argument("--starter", choices=sorted(STARTERS), default="blank", help="Starter specification (default: blank)")
    init.add_argument("--target", choices=["php", "fastapi", "nestjs"], default="fastapi", help="Target (default: fastapi)")
    init.add_argument("--database", choices=["mysql", "postgresql", "sqlite"], default="sqlite", help="Database (default: sqlite)")
    init.add_argument("--force", action="store_true", help="Overwrite an existing file")

    build = commands.add_parser("build", help="Generate a project from a .sem specification")
    _add_build_arguments(build)

    check = commands.add_parser("check", help="Validate a specification and show the planned API without generating")
    check.add_argument("semantic_file", help="Path to the .sem source file")
    check.add_argument("--target", help="Override semantic TARGET for this run")

    doctor = commands.add_parser("doctor", help="Check the installed compiler and optional runtime tools")
    doctor.add_argument("--docker", action="store_true", help="Require Docker Compose and a reachable daemon")
    commands.add_parser("modules", help="List bundled modules and their runtime effects")
    commands.add_parser("profiles", help="List bundled profiles and their direct module selections")
    commands.add_parser("targets", help="List available targets")
    commands.add_parser("version", help="Print the SEMARC version")

    args = parser.parse_args(argv)
    if args.command == "init":
        return init_command(args)
    if args.command == "build":
        return build_command(args)
    if args.command == "check":
        return check_command(args)
    if args.command == "doctor":
        from semarc.compiler.doctor import doctor

        return doctor(args.docker)
    if args.command == "modules":
        from semarc.architecture.stdlib import StdlibLoader

        for module in sorted(StdlibLoader().load_all(), key=lambda item: item.name):
            print(f"{module.name:<26}{module.runtime or 'Metadata only'}")
        return 0
    if args.command == "profiles":
        from semarc.architecture.profiles.loader import ProfileLoader

        for profile in ProfileLoader().load_all().all():
            parent = f" (extends {', '.join(profile.extends)})" if profile.extends else ""
            print(f"{profile.name:<24}{', '.join(profile.modules)}{parent}")
        return 0
    if args.command == "targets":
        return targets_command()
    print(f"semarc {SEMARC_VERSION}")
    return 0


def legacy_main(argv: list[str] | None = None) -> int:
    """`python3 main.py app.sem [options]`, equivalent to `semarc build`."""
    parser = argparse.ArgumentParser(description="Compile semantic architecture into backend code.")
    _add_build_arguments(parser)
    return build_command(parser.parse_args(argv))


def init_command(args: argparse.Namespace) -> int:
    project = pascal_case(re.sub(r"[^A-Za-z0-9]+", "_", args.name).strip("_"))
    if not project or not project[0].isalpha():
        print(f"Project name must start with a letter: {args.name}")
        return 1
    path = Path(f"{args.name}.sem")
    if path.is_symlink() or (path.exists() and not path.is_file()):
        print(f"Refusing to overwrite a symbolic link or non-file: {path}")
        return 1
    if path.exists() and not args.force:
        print(f"{path} already exists; pass --force to overwrite it")
        return 1

    starter = (STARTERS[args.starter]).read_text(encoding="utf-8")
    content = (
        starter.replace("{{project}}", project)
        .replace("{{target}}", args.target.upper())
        .replace("{{database}}", args.database.upper())
    )
    path.write_text(content, encoding="utf-8", newline="\n")
    print(f"Wrote {path} ({args.starter} starter, target {args.target}, database {args.database})")
    print("Next steps:")
    print(f"  semarc check {path}")
    print(f"  semarc build {path} --output {args.name}")
    print(f"  cd {args.name} && docker compose up --build")
    return 0


def build_command(args: argparse.Namespace) -> int:
    source_path = Path(args.semantic_file)
    if not source_path.is_file():
        print(f"Semantic source file not found: {source_path}")
        return 1
    context = _compile(
        source_path,
        debug=args.debug,
        target_override=args.target,
        output_dir=args.output,
        force_output=args.force,
    )
    if context is None:
        return 1

    if context.resolved_modules:
        print("Modules Loaded:")
        for module in context.resolved_modules:
            print(f"* {module.name}")
        if context.dependency_resolved_modules:
            print("Resolved Through Dependencies:")
            for module in context.dependency_resolved_modules:
                print(f"* {module.name}")
        if context.module_requirements:
            print("Requirements:")
            for requirement in context.module_requirements:
                print(f"* {requirement}")
        if context.module_conflicts:
            print("Conflicts:")
            for conflict in context.module_conflicts:
                print(f"* {conflict}")
        print("Compilation Successful")
    print(f"Generated {context.target_profile['target']} backend in {context.output_dir}/")
    return 0


def check_command(args: argparse.Namespace) -> int:
    source_path = Path(args.semantic_file)
    if not source_path.is_file():
        print(f"Semantic source file not found: {source_path}")
        return 1
    context = _compile(source_path, target_override=args.target, generate=False)
    if context is None:
        return 1

    ir = context.ir
    database = ir["config"]["database"]["engine"]
    print(f"Project {ir['project']} (target {context.target_profile['target']}, database {database})")
    if ir.get("auth"):
        print(f"Auth: {ir['auth']['strategy']} on model {ir['auth']['model']}")
    print("Models: " + ", ".join(model["name"] for model in ir["models"]))
    print("Routes:")
    width = max((len(route["path"]) for route in ir["routes"]), default=10)
    for route in ir["routes"]:
        operation = route["operation"]
        subject = operation.get("model") or ""
        owner = " (owner only)" if operation.get("owner_only") else ""
        roles = " (roles: " + ", ".join(route["roles"]) + ")" if route.get("roles") else ""
        print(f"  {route['method']:<7}{route['path']:<{width + 2}}{route['access']:<11}{operation['kind']} {subject}{owner}{roles}".rstrip())

    report = context.architecture_report
    analysis = context.architecture_analysis_report
    findings = [
        ("error", item) for item in report.get("errors", [])
    ] + [
        ("warning", item) for item in report.get("warnings", []) + analysis.get("warnings", [])
    ] + [
        ("recommendation", item) for item in report.get("recommendations", []) + analysis.get("recommendations", [])
    ]
    print(f"Diagnostics: score {report.get('score', 0)}, {len(findings)} finding(s)")
    for level, item in findings:
        print(f"  {level} {item['code']}: {item['message']}")
    return 1 if report.get("errors") else 0


def targets_command() -> int:
    from semarc.generator.targets import TargetRegistry

    for target in TargetRegistry.builtins().all():
        print(f"{target.name:<10}{target.language:<12}{target.description}")
    return 0


def _compile(source_path: Path, **options) -> CompilerContext | None:
    try:
        return compile_semantic_file(source_path, **options)
    except (OSError, UnicodeError) as error:
        print(f"File error: {error}")
        return None
    except tuple(COMPILER_ERRORS) as error:
        template = next(message for error_type, message in COMPILER_ERRORS.items() if isinstance(error, error_type))
        print(template.format(error=error))
        return None


def _add_build_arguments(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("semantic_file", help="Path to the .sem source file")
    parser.add_argument("--target", help="Override semantic TARGET for this run")
    parser.add_argument("--output", default="output", help="Directory for the generated project (default: output)")
    parser.add_argument(
        "--force",
        action="store_true",
        help="Replace a non-empty output directory that was not generated by SEMARC",
    )
    parser.add_argument("--debug", action="store_true", help="Print tokens, AST, and Architecture IR")
