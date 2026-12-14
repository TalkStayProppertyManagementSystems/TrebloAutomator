"""Smoke tests for player skip/advance helpers (no Qt UI)."""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from treblo_app.ui.project_player import (  # noqa: E402
    next_unheard_index,
    should_auto_advance,
    title_is_heard,
)


def main() -> None:
    assert title_is_heard("Samba (heard)")
    assert title_is_heard("+9 Samba (heard)")
    assert not title_is_heard("Samba")
    assert not title_is_heard("+9 Samba")

    tracks = [
        {"id": "1", "title": "A (heard)"},
        {"id": "2", "title": "B"},
        {"id": "3", "title": "C (heard)"},
        {"id": "4", "title": "D"},
    ]
    assert next_unheard_index(tracks, 0) == 1
    assert next_unheard_index(tracks, 1) == 3
    assert next_unheard_index(tracks, 3) == 1
    assert next_unheard_index(
        [{"id": "1", "title": "X (heard)"}],
        0,
    ) == -1

    assert should_auto_advance(
        position_ms=50_000,
        duration_ms=100_000,
        advance_pct=50,
        already_fired=False,
    )
    assert not should_auto_advance(
        position_ms=49_000,
        duration_ms=100_000,
        advance_pct=50,
        already_fired=False,
    )
    assert not should_auto_advance(
        position_ms=90_000,
        duration_ms=100_000,
        advance_pct=50,
        already_fired=True,
    )
    assert should_auto_advance(
        position_ms=100_000,
        duration_ms=100_000,
        advance_pct=100,
        already_fired=False,
    )
    print("OK player rules")


if __name__ == "__main__":
    main()
