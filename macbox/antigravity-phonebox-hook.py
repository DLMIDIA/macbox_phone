#!/usr/bin/env python3
"""Antigravity lifecycle hook that pushes status and notifications to PhoneBox."""

import json
import os
import sys
import urllib.error
import urllib.request

PHONEBOX_BASE = "http://127.0.0.1:8765"


def post_json(path: str, payload: dict, timeout: float = 1.5) -> None:
    """Send a fire-and-forget JSON POST to the local PhoneBox agent."""
    data = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(
        f"{PHONEBOX_BASE}{path}",
        data=data,
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout):
            pass
    except (urllib.error.URLError, TimeoutError, OSError):
        pass


def workspace_label(payload: dict) -> str:
    """Return a short workspace name from the hook input payload."""
    paths = payload.get("workspacePaths") or []
    if paths and isinstance(paths, list):
        name = os.path.basename(str(paths[0]).rstrip("/\\"))
        if name:
            return name
    return "Mac"


def main() -> None:
    event = sys.argv[1] if len(sys.argv) > 1 else "Stop"
    raw = sys.stdin.read().strip()
    try:
        payload = json.loads(raw) if raw else {}
    except json.JSONDecodeError:
        payload = {}

    project = workspace_label(payload)

    if event == "SessionStart":
        post_json(
            "/api/push/antigravity",
            {
                "title": "Google Antigravity",
                "value": "Sessão ativa",
                "sub": project,
                "level": "ok",
                "icon": "🤖",
            },
        )
    elif event == "Stop":
        post_json(
            "/api/push/antigravity",
            {
                "title": "Google Antigravity",
                "value": "Pronto",
                "sub": f"Última tarefa em {project}",
                "level": "ok",
                "icon": "✅",
            },
        )
        post_json(
            "/api/notify",
            {
                "title": "Antigravity",
                "text": f"Tarefa concluída em {project}",
                "level": "ok",
                "sound": True,
                "vibrate": True,
                "wake": True,
                "seconds": 5,
            },
        )

    print("{}")


if __name__ == "__main__":
    main()
