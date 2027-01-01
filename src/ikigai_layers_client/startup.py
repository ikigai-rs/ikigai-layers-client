"""Check distribution ownership before importing the command's dependencies."""

import sys
from importlib import metadata


def _installed(name: str) -> bool:
    try:
        metadata.version(name)
    except metadata.PackageNotFoundError:
        return False
    return True


def run() -> None:
    """Run the command, unless two distributions own the same package files."""
    if _installed("ikigai") and _installed("ikigai-python"):
        print(
            "ikigai-layers: both ikigai and ikigai-python are installed; "
            "run python -m pip uninstall ikigai, then reinstall ikigai-layers-client.",
            file=sys.stderr,
        )
        sys.exit(2)

    from .cli import run as run_cli

    run_cli()
