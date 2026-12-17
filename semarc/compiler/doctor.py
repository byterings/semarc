"""Read-only checks for the installed compiler and optional Docker environment."""
import platform
import shutil
import subprocess
from pathlib import Path

from semarc.architecture.profiles.loader import ProfileLoader, ProfileLoadingError
from semarc.architecture.stdlib import StdlibLoader, StdlibLoadingError
from semarc.compiler.version import SEMARC_VERSION
from semarc.generator.targets import TargetRegistry


def doctor(require_docker: bool = False) -> int:
    print(f"SEMARC {SEMARC_VERSION} / Python {platform.python_version()}")
    root = Path(__file__).resolve().parents[1]
    try:
        modules = StdlibLoader().load_all()
        profiles = ProfileLoader().load_all().all()
        targets = TargetRegistry.builtins().all()
        starters = sorted((root / "starters").glob("*.sem"))
        missing = [
            target.name for target in targets
            if not any((root / "templates" / target.name).rglob("*.tpl"))
        ]
        if not all((modules, profiles, targets, starters)) or missing:
            print("Incomplete compiler data. Reinstall SEMARC and retry.")
            return 1
    except (OSError, ValueError, ProfileLoadingError, StdlibLoadingError) as error:
        print(f"Compiler data unavailable: {error}")
        return 1
    print(f"Found {len(targets)} targets, {len(starters)} starters, {len(modules)} modules and {len(profiles)} profiles.")
    if not require_docker:
        print("Use semarc doctor --docker to check Docker Compose and the daemon.")
        return 0

    if not shutil.which("docker"):
        print("Docker CLI missing. Install Docker with the Compose plugin.")
        return 1
    for label, command in [
        ("Compose plugin", ["docker", "compose", "version", "--short"]),
        ("Docker daemon", ["docker", "info", "--format", "{{.ServerVersion}}"]),
    ]:
        try:
            result = subprocess.run(command, capture_output=True, text=True, timeout=10)
        except (OSError, subprocess.TimeoutExpired):
            print(f"{label} unavailable. Check your Docker installation and permissions.")
            return 1
        if result.returncode:
            print(f"{label} unavailable. Run {' '.join(command[:2])} to troubleshoot.")
            return 1
        print(f"{label} {result.stdout.strip()}")
    return 0
