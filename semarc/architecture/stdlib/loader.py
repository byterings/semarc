from pathlib import Path

from semarc.architecture.stdlib.module_definition import ModuleDefinition


class StdlibLoadingError(Exception):
    def __init__(self, code: str, message: str, source: Path | None = None) -> None:
        source_text = f"\nSource: {source}" if source else ""
        super().__init__(f"{code} {message}{source_text}")
        self.code = code
        self.source = source


class StdlibLoader:
    """Discovers metadata-only stdlib modules from module.yaml files."""

    REQUIRED_FIELDS = {"name", "version", "description"}
    LIST_FIELDS = {"depends", "requires", "conflicts"}

    def __init__(self, stdlib_dir: str | Path = Path(__file__).resolve().parents[2] / "stdlib") -> None:
        self.stdlib_dir = Path(stdlib_dir)

    def load_all(self) -> list[ModuleDefinition]:
        if not self.stdlib_dir.exists():
            return []

        try:
            module_files = sorted(self.stdlib_dir.rglob("module.yaml"))
        except OSError as error:
            raise StdlibLoadingError("SEM5004", f"Stdlib loading failed: {error}", self.stdlib_dir) from error

        return [self.load(path) for path in module_files]

    def load(self, path: str | Path) -> ModuleDefinition:
        path = Path(path)
        try:
            metadata = self._read_yaml_subset(path)
        except OSError as error:
            raise StdlibLoadingError("SEM5004", f"Stdlib loading failed: {error}", path) from error

        missing = sorted(self.REQUIRED_FIELDS - set(metadata))
        if missing:
            raise StdlibLoadingError(
                "SEM5003",
                "Invalid module definition; missing fields: " + ", ".join(missing),
                path,
            )
        dependencies = metadata.get("depends", [])
        if not isinstance(dependencies, list) or not all(isinstance(item, str) and item for item in dependencies):
            raise StdlibLoadingError(
                "SEM6003",
                "Invalid module dependency definition",
                path,
            )
        requirements = metadata.get("requires", [])
        conflicts = metadata.get("conflicts", [])
        if not isinstance(requirements, list) or not all(isinstance(item, str) and item for item in requirements):
            raise StdlibLoadingError(
                "SEM7003",
                "Invalid module constraint definition",
                path,
            )
        if not isinstance(conflicts, list) or not all(isinstance(item, str) and item for item in conflicts):
            raise StdlibLoadingError(
                "SEM7003",
                "Invalid module constraint definition",
                path,
            )

        return ModuleDefinition(
            name=metadata["name"],
            version=metadata["version"],
            description=metadata["description"],
            source_path=path,
            runtime=metadata.get("runtime", ""),
            dependencies=dependencies,
            requirements=requirements,
            conflicts=conflicts,
        )

    def _read_yaml_subset(self, path: Path) -> dict:
        metadata: dict = {}
        current_list_key = None
        for raw_line in path.read_text(encoding="utf-8").splitlines():
            line = raw_line.strip()
            if not line or line.startswith("#"):
                continue
            if line.startswith(("- ", "* ")):
                if current_list_key not in self.LIST_FIELDS:
                    raise StdlibLoadingError("SEM5003", "Invalid module definition line", path)
                item = line[2:].strip().strip("\"'")
                if not item:
                    if current_list_key == "depends":
                        raise StdlibLoadingError("SEM6003", "Invalid module dependency definition", path)
                    raise StdlibLoadingError("SEM7003", "Invalid module constraint definition", path)
                metadata.setdefault(current_list_key, []).append(item)
                continue

            if ":" not in line:
                raise StdlibLoadingError("SEM5003", "Invalid module definition line", path)
            key, value = line.split(":", 1)
            key = key.strip()
            value = value.strip().strip("\"'")
            current_list_key = None
            if key in self.LIST_FIELDS:
                if value:
                    if key == "depends":
                        raise StdlibLoadingError("SEM6003", "Invalid module dependency definition", path)
                    raise StdlibLoadingError("SEM7003", "Invalid module constraint definition", path)
                metadata[key] = []
                current_list_key = key
                continue
            metadata[key] = value
        return metadata
