import json
from types import SimpleNamespace

import pytest

from ikigai_layers_client import cli, feeds, onboard


class EntriesDoor:
    def __init__(self, layer, pages):
        self.layer = layer
        self.pages = pages
        self.reads = []

    def source(self, iri, **args):
        assert iri == f"urn:layer:{self.layer}:entries"
        assert args["as"] == "application/ld+json"
        self.reads.append(args["after"])
        return SimpleNamespace(data=json.dumps(self.pages[args["after"]]))


def entry(seq):
    return {"@id": f"urn:entry:{seq}", "seq": str(seq), "@type": "Message", "text": f"note {seq}"}


def cursor(seq, layer="talk"):
    return {"@id": f"urn:layer:{layer}:entries", "continueAfter": str(seq)}


def test_feed_follows_short_pages_without_yielding_cursor():
    first, last = entry(1), entry(6)
    d = EntriesDoor("talk", {"0": {"@graph": [first, cursor(5)]}, "5": {"@graph": [last]}})
    assert list(feeds.pages(d, "talk")) == [first, last]
    assert d.reads == ["0", "5"]


@pytest.mark.parametrize(
    ("key", "value"),
    [
        ("continueAfter", "2"),
        ("continueAfter", 2),
        ("layers:continueAfter", "2"),
        ("https://ikigai-rs.dev/ns/layers#continueAfter", [{"@value": 2}]),
    ],
)
def test_cursor_can_equal_last_kept_sequence(key, value):
    first, second, last = entry(1), entry(2), entry(3)
    marker = {"@id": "urn:layer:talk:entries", key: value}
    d = EntriesDoor("talk", {"0": {"@graph": [first, second, marker]}, "2": {"@graph": [last]}})
    assert list(feeds.pages(d, "talk")) == [first, second, last]
    assert d.reads == ["0", "2"]


def test_cursor_behind_highest_page_sequence_is_refused():
    first, second, last = entry(5), entry(6), entry(7)
    d = EntriesDoor(
        "talk",
        {"0": {"@graph": [second, first, cursor(5)]}, "5": {"@graph": [second, last]}},
    )
    with pytest.raises(ValueError, match=r"layer `talk`.*cursor.*without advancing"):
        list(feeds.pages(d, "talk"))
    assert d.reads == ["0"]


@pytest.mark.parametrize("value", ["abc", 1.5, True])
def test_noninteger_cursor_is_refused_with_layer_and_value(value):
    node = {**cursor(0), "continueAfter": value}
    d = EntriesDoor("talk", {"0": {"@graph": [entry(1), node]}, "1": {"@graph": []}})
    with pytest.raises(ValueError) as exc:
        list(feeds.pages(d, "talk"))
    assert str(exc.value) == f"layer `talk` returned an invalid entries cursor {value!r}"
    assert d.reads == ["0"]


@pytest.mark.parametrize("as_json", [False, True])
def test_read_follows_short_pages_without_printing_cursor(as_json, capsys):
    first, last = entry(3), entry(6)
    context = {"seq": "https://ikigai-rs.dev/ns/layers#seq"}
    d = EntriesDoor(
        "talk",
        {"2": {"@context": context, "@graph": [first, cursor(5)]}, "5": {"@graph": [last]}},
    )
    args = cli._parser().parse_args(
        ["read", "talk", "--after", "2", *(["--json"] if as_json else [])]
    )
    assert cli.cmd_read(d, args) == 0
    output = capsys.readouterr().out
    if as_json:
        assert json.loads(output) == {"@context": context, "@graph": [first, last]}
    else:
        assert "urn:entry:3" in output and "urn:entry:6" in output
        assert "urn:layer:talk:entries" not in output
    assert d.reads == ["2", "5"]


def test_grants_poll_finds_entitlement_after_short_page():
    grant = {"@id": "urn:grant:6", "@type": "Entitlement", "fingerprint": "mine", "seq": "6"}
    d = EntriesDoor(
        "grants", {"0": {"@graph": [entry(1), cursor(5, "grants")]}, "5": {"@graph": [grant]}}
    )
    assert onboard._poll(d, "mine") == [grant]
    assert d.reads == ["0", "5"]


def test_nonadvancing_cursor_is_refused():
    d = EntriesDoor(
        "talk", {"0": {"@graph": [entry(1), cursor(1)]}, "1": {"@graph": [entry(2), cursor(1)]}}
    )
    with pytest.raises(ValueError, match="without advancing"):
        list(feeds.pages(d, "talk"))
    assert d.reads == ["0", "1"]


def test_older_host_uses_last_sequence_until_short_page(monkeypatch, capsys):
    monkeypatch.setattr(cli, "PAGE", 2)
    first, second, last = entry(1), entry(2), {**entry(3), "continueAfter": "99"}
    d = EntriesDoor("talk", {"0": {"@graph": [second, first]}, "2": {"@graph": [last]}})
    assert cli.cmd_read(d, cli._parser().parse_args(["read", "talk", "--json"])) == 0
    assert json.loads(capsys.readouterr().out)["@graph"] == [first, second, last]
    assert d.reads == ["0", "2"]


def test_nonadvancing_full_page_without_cursor_is_still_refused():
    d = EntriesDoor("talk", {"0": {"@graph": [entry(0)] * 25}})
    with pytest.raises(ValueError, match="without advancing"):
        list(feeds.pages(d, "talk"))
    assert d.reads == ["0"]
