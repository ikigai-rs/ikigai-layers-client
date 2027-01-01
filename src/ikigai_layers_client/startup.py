"""Check distribution ownership before importing the command's dependencies."""

import sys
from importlib import metadata

# Forced, because pip takes ikigai-python for installed after the old distribution is removed,
# and the files the two shared are gone.
SOURCE = "git+https://github.com/ikigai-rs/ikigai-layers-client"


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
            "run python -m pip uninstall ikigai, then python -m pip install "
            f"--force-reinstall '{SOURCE}'.",
            file=sys.stderr,
        )
        sys.exit(2)

    from .cli import run as run_cli

    run_cli()
