#!/usr/bin/env python3
"""Update the daily water intake goal (ml) in PhoneBox config and reload the panel."""

from __future__ import annotations

import json
import sys
import urllib.error
import urllib.request
from pathlib import Path

PHONEBOX_BASE = "http://127.0.0.1:8765"
CONFIG_PATH = Path.home() / "Library/Application Support/PhoneBox/config.json"


def post_json(path: str, payload: dict | None = None, timeout: float = 2.5) -> None:
    """Post optional JSON to the local PhoneBox agent."""
    data = json.dumps(payload).encode("utf-8") if payload is not None else b""
    headers = {"Content-Type": "application/json"} if payload is not None else {}
    req = urllib.request.Request(
        f"{PHONEBOX_BASE}{path}", data=data, headers=headers, method="POST"
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout):
            pass
    except (urllib.error.URLError, TimeoutError, OSError):
        pass


def main() -> None:
    if len(sys.argv) < 2:
        print("Uso: phonebox-water-goal.py <ml>", file=sys.stderr)
        sys.exit(1)

    try:
        goal_ml = int(round(float(sys.argv[1])))
    except ValueError:
        print("Valor inválido para meta em ml.", file=sys.stderr)
        sys.exit(1)

    goal_ml = max(500, min(6000, goal_ml))

    cfg = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
    updated = False
    for page in cfg.get("pages", []):
        for widget in page.get("widgets", []):
            if widget.get("type") == "water-intake":
                widget.setdefault("options", {})["goalMl"] = goal_ml
                updated = True

    if updated:
        CONFIG_PATH.write_text(
            json.dumps(cfg, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
        )
        post_json("/api/refresh?reload=1")
        post_json(
            "/api/notify",
            {
                "title": "Meta de água atualizada",
                "text": f"Nova meta diária: {goal_ml} ml",
                "level": "ok",
                "sound": True,
                "vibrate": True,
                "seconds": 4,
            },
        )


if __name__ == "__main__":
    main()
