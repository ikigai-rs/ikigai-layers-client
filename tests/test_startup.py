"""Distribution conflicts are caught before importing the client dependencies."""

import importlib.metadata
import sys
import types

import pytest

from ikigai_layers_client import startup


@pytest.mark.parametrize("installed", [{"ikigai"}, {"ikigai-python"}])
def test_one_distribution_starts(monkeypatch, installed):
    def version(name):
        if name not in installed:
            raise importlib.metadata.PackageNotFoundError(name)
        return "1"

    called = []
    monkeypatch.setattr(startup.metadata, "version", version)
    monkeypatch.setitem(
        sys.modules,
        "ikigai_layers_client.cli",
        types.SimpleNamespace(run=lambda: called.append(True)),
    )
    startup.run()
    assert called == [True]


def test_both_distributions_stop_before_import(monkeypatch, capsys):
    monkeypatch.setattr(startup.metadata, "version", lambda name: "1")
    with pytest.raises(SystemExit) as exit_info:
        startup.run()
    assert exit_info.value.code == 2
    assert capsys.readouterr().err == (
        "ikigai-layers: both ikigai and ikigai-python are installed; "
        "run python -m pip uninstall ikigai, then python -m pip install --force-reinstall "
        "'git+https://github.com/ikigai-rs/ikigai-layers-client'.\n"
    )
