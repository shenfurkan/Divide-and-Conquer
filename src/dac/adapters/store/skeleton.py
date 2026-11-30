"""Read cluster descriptions and atomically refresh an explicitly configured text/JSON output."""

import json
import os
import tempfile
from pathlib import Path

from ...core.errors import ConfigError


def read_clusters(path: Path) -> dict[str, tuple[str, tuple[str, ...]]]:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (ValueError, OSError) as error:
        raise ConfigError(f"{path}: cannot read skeleton cluster map: {error}; "
                          "fix skeleton.cluster_map") from error
    clusters = data.get("clusters") if isinstance(data, dict) else None
    if not isinstance(clusters, dict) or not clusters:
        raise ConfigError(f"{path}: skeleton cluster map needs a non-empty 'clusters' object")
    result = {}
    for name, cluster in clusters.items():
        purpose = cluster.get("purpose") if isinstance(cluster, dict) else None
        patterns = cluster.get("modules") if isinstance(cluster, dict) else None
        if (not isinstance(purpose, str) or len(purpose.splitlines()) != 1
                or not isinstance(patterns, list) or not patterns
                or not all(isinstance(pattern, str) and pattern for pattern in patterns)):
            raise ConfigError(f"{path}: skeleton cluster {name!r} needs a one-line purpose "
                              "and non-empty 'modules' path patterns")
        result[name] = purpose, tuple(patterns)
    return result


def write_skeleton(project: Path, output: str, text: str) -> None:
    write_configured_output(project, output, text, "skeleton output")


def write_configured_output(project: Path, output: str, text: str, label: str) -> None:
    path = project / output
    if path.is_symlink() or not path.resolve().is_relative_to(project):
        raise ConfigError(f"{output}: {label} points outside its configured path; "
                          "choose a regular file inside the project")
    temporary = None
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as handle:
            temporary = Path(handle.name)
            handle.write(text.encode("utf-8"))
        os.replace(temporary, path)
    except OSError as error:
        raise ConfigError(f"{output}: cannot write {label}: {error}; check the output path "
                          "and permissions") from error
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)
