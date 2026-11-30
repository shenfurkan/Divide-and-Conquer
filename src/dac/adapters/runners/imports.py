"""Fresh-process import check: every selected module imported in several orders.

An import-order dependency only appears when the modules are imported in the wrong order, so the
check runs one new interpreter per order (sorted, reversed, and by depth). It executes project
code; `dac verify --imports none` is the explicit way to turn that off.
"""

import json
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True, slots=True, order=True)
class ImportFailure:
    order: str
    module: str
    message: str


_SCRIPT = """\
import importlib, json, sys
sys.path.insert(0, sys.argv[1])
for name in json.loads(sys.argv[2]):
    try:
        importlib.import_module(name)
    except BaseException:
        print("__DAC_FAILED__" + name, file=sys.stderr)
        raise
"""


def fresh_import(project: Path, source_dir: Path, modules: list[str],
                 timeout: float = 60.0) -> tuple[ImportFailure, ...]:
    """Import `modules` in three orders; one failure per order is enough to diagnose."""
    orders = {
        "sorted": sorted(modules),
        "reversed": sorted(modules, reverse=True),
        "depth": sorted(modules, key=lambda name: (name.count("."), name)),
    }
    failures = []
    for label, order in orders.items():
        try:
            completed = subprocess.run(
                [sys.executable, "-B", "-c", _SCRIPT, str(source_dir), json.dumps(order)],
                cwd=project, capture_output=True, text=True, timeout=timeout, check=False)
        except (OSError, subprocess.TimeoutExpired) as error:
            failures.append(ImportFailure(label, "<process>", str(error)))
            continue
        if completed.returncode == 0:
            continue
        stderr = completed.stderr.splitlines()
        marker = next((line for line in reversed(stderr)
                       if line.startswith("__DAC_FAILED__")), "")
        module = marker.removeprefix("__DAC_FAILED__") or "<unknown>"
        lines = [line for line in stderr if line and not line.startswith("__DAC_FAILED__")]
        failures.append(ImportFailure(label, module, lines[-1] if lines else "import failed"))
    return tuple(failures)
