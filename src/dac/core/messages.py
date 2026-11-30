"""Every user-facing violation text in one place.

Error messages are the documentation people read most, so they follow the rules summarised in
Irving et al. (2021, *Research Software Engineering with Python*, §12.2) from Becker et al.
(2016): state the cause, not the effect; point at the real location; be specific; use the
reader's vocabulary (layers, packages, modules, imports; no internal rank tuples); do not
blame; no humour; one consistent vocabulary. Each message comes with an actionable hint, as
Google's static-analysis criteria require (Winters et al. 2020, *Software Engineering at
Google*, ch. 20: "be understandable", "be actionable and easy to fix").
"""

UPWARD_ACROSS = ("{source} imports {target}, but {target_package} is in layer {target_layer}, "
                 "above {source_package} in layer {source_layer}")
UPWARD_ACROSS_HINT = ("move what {source} needs from {target} into layer {source_layer} or "
                      "below, or pass it in from a caller in layer {target_layer} or above")

UPWARD_WITHIN = ("{source} imports {target}, but {target_package} is listed after "
                 "{source_package} in layer {source_layer}")
UPWARD_WITHIN_HINT = ("move the shared piece into {source_package} or a package listed before "
                      "it, or list {target_package} first if it really is the lower one")

UNREGISTERED = "{module} is in no layer"
UNREGISTERED_HINT = ("add its package to the layers in [tool.dac], or to exempt if it is an "
                     "entry point")

MODULE_CYCLE = "modules import each other in a cycle: {members}"
MODULE_CYCLE_HINT = ("break one of the imports shown: move the shared contract into a module "
                     "both can import downward, or let the lower module return a plain result "
                     "and the caller decide")

PACKAGE_CYCLE = "packages import each other in a cycle: {members}"
PACKAGE_CYCLE_HINT = ("remove the imports shown in one direction, or order these packages in "
                      "one layer so that only the lower one is imported")

CYCLE_CUT = "fewest imports to change to break it: {cuts}; "
CYCLE_CUT_ITEM = "{source} -> {target} ({count} import(s), first at {location})"

DEPRECATED = "{source} imports {target}, which is deprecated"
DEPRECATED_HINT = "import {replacement} instead"
DEPRECATED_PATH = "retired path {path} exists again"
DEPRECATED_PATH_HINT = "move the contents to their current owner and remove the retired path"

EXTERNAL_IMPORT = "{source} imports {target} outside its allowed module prefixes: {prefixes}"
EXTERNAL_IMPORT_HINT = "route this dependency through an allowed module"
PRIVATE_IMPORT = "{source} imports private name {target}"
PRIVATE_IMPORT_HINT = "use the external package's documented public API"

MODULE_LINES = "{module} has {actual} lines > {limit}"
MODULE_LINES_HINT = "split a cohesive responsibility into its own module"
ROOT_MODULES = "the root package has {actual} direct Python files > {limit}"
ROOT_MODULES_HINT = "move a flat module to its owning package"
MODULE_SHIMS = "{actual} modules replace themselves in sys.modules > {limit}"
MODULE_SHIMS_HINT = "point callers at the canonical module and remove the replacement"
INTERNAL_FACADES = "{actual} internal package initialisers import their children > {limit}"
INTERNAL_FACADES_HINT = "import the child at its actual caller and keep the initialiser thin"
UNRESOLVED_IMPORT = "{source} has an unresolved import of {target}"
UNRESOLVED_IMPORT_HINT = "import the current module path or restore the missing local module"

STALE_LAYER = ("layer entry {prefix!r} matches no module under {root}; check the spelling or "
               "remove the entry")
STALE_EXEMPT = ("exempt entry {name!r} matches no module under {root}; check the spelling or "
                "remove the entry")
MISSING_REPLACEMENT = ("deprecated {old!r} points to {new!r}, but no module {new!r} exists "
                       "under {root}")
