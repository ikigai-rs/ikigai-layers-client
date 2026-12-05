"""Page through the door's JSON-LD entries, keeping cursors out of the results."""

import json

from . import files
from .message import IK

_LAYERS = "https://ikigai-rs.dev/ns/layers#"
_SEQ = ("seq", "ik:seq", IK + "seq")
_CURSOR = ("continueAfter", "layers:continueAfter", _LAYERS + "continueAfter")


def sequence(node):
    """Read a sequence from a compact or expanded JSON-LD stamp."""
    for key in _SEQ:
        if key in node:
            values = node[key]
            values = values if isinstance(values, list) else [values]
            return max((int(files.one(v) or 0) for v in values), default=0)
    return 0


def pages(d, layer, *, limit, after=0, **filters):
    """Yield each page's context and entries, using the host cursor when supplied."""
    while True:
        answer = d.source(
            f"urn:layer:{layer}:entries",
            after=str(after),
            limit=str(limit),
            **filters,
            **{"as": "application/ld+json"},
        )
        doc = json.loads(answer.data)
        graph = doc.get("@graph", []) if isinstance(doc, dict) else None
        if not isinstance(graph, list) or any(not isinstance(node, dict) for node in graph):
            raise ValueError(f"layer `{layer}` did not return a JSON-LD graph")
        entries, cursors = [], []
        for node in graph:
            key = next((key for key in _CURSOR if key in node), None)
            if key is not None and not any(key in node for key in _SEQ):
                cursors.append(files.one(node[key]))
            else:
                entries.append(node)
        yield doc.get("@context"), entries
        if not entries or (not cursors and len(entries) < limit):
            return
        last_seq = max(map(sequence, entries))
        if cursors:
            if len(cursors) != 1:
                raise ValueError(f"layer `{layer}` returned an invalid entries cursor")
            cursor = cursors[0]
            try:
                if type(cursor) not in (int, str):
                    raise ValueError
                next_after = int(cursor)
            except ValueError:
                raise ValueError(
                    f"layer `{layer}` returned an invalid entries cursor {cursor!r}"
                ) from None
            if next_after < last_seq:
                raise ValueError(
                    f"layer `{layer}` returned an entries cursor without advancing to "
                    f"the page's highest sequence ({next_after} is below {last_seq})"
                )
        else:
            next_after = last_seq
        if next_after <= after:
            raise ValueError(f"layer `{layer}` returned entries without advancing its sequence")
        after = next_after
