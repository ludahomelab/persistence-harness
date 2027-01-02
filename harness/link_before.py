"""Runs of this fork from before 1.3.0 that had a connection to an AI in another harness (peer.py).

The fork called the texts of such a connection peer_in and peer_out, and its marks peer_unsent and so on. Since 1.3.0
those names are the original program's, for two models in one run (peer_messages.py). Nothing of such a run is
changed in its archive: its texts are told apart by what they lack. Its marks go on under Link's own names."""

from __future__ import annotations

from . import archive as A

_MARKS = ("peer_unsent", "peer_taken", "peer_unread", "peer_offered")
_ONLY_THEN = ("peer_unread", "peer_offered")


def of_before(item) -> bool:
    """Whether an item holds what an AI in another harness wrote. One of the other model of a pair
    always says which connection it came by."""
    return item.source == A.PEER and not (item.kind == A.PEER_IN and item.meta.get("connection"))


def sent_before(item) -> bool:
    return item.kind == A.PEER_OUT and not item.meta.get("connection")


def rename_marks(store) -> None:
    """Before a run goes on: what was not read or not sent yet then still is."""
    marks = ",".join("?" * len(_ONLY_THEN))
    if store.db.execute(f"SELECT 1 FROM state WHERE key IN ({marks}) LIMIT 1", _ONLY_THEN).fetchone():
        with store.tx():
            store.db.executemany("UPDATE OR REPLACE state SET key=? WHERE key=?",
                                 [(key.replace("peer_", "link_"), key) for key in _MARKS])
