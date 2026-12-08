#!/usr/bin/env python3
"""Antigravity lifecycle hook: switches phone to the Antigravity tab and shows real-time summaries."""

from __future__ import annotations

import datetime
import json
import os
import sys
import urllib.error
import urllib.request
from pathlib import Path

PHONEBOX_BASE = "http://127.0.0.1:8765"
HISTORY_FILE = Path.home() / "Library/Caches/phonebox-agy-history.json"
MAX_HISTORY = 5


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
    cwd = payload.get("cwd") or ""
    if cwd:
        return os.path.basename(str(cwd).rstrip("/\\")) or "Mac"
    return "Mac"


def _extract_text(obj) -> str:
    """Extract readable text from an Antigravity transcript JSON line."""
    if isinstance(obj, str):
        return obj
    if not isinstance(obj, dict):
        return ""
    for key in ("text", "content", "message", "summary", "output"):
        val = obj.get(key)
        if isinstance(val, str) and val.strip():
            return val
        if isinstance(val, list):
            parts = [_extract_text(item) for item in val]
            joined = " ".join(p for p in parts if p).strip()
            if joined:
                return joined
        if isinstance(val, dict):
            nested = _extract_text(val)
            if nested:
                return nested
    for key in ("parts", "candidates", "response", "assistant"):
        val = obj.get(key)
        if val:
            nested = _extract_text(val)
            if nested:
                return nested
    return ""


def extract_last_summary(payload: dict) -> str:
    """Read the latest assistant summary from transcriptPath (bounded tail read)."""
    tpath = payload.get("transcriptPath")
    if tpath and isinstance(tpath, str) and os.path.isfile(tpath):
        try:
            with open(tpath, "rb") as fh:
                fh.seek(0, os.SEEK_END)
                size = fh.tell()
                fh.seek(max(0, size - 65536))
                tail = fh.read().decode("utf-8", errors="ignore")
            for line in reversed(tail.splitlines()):
                line = line.strip()
                if not line:
                    continue
                try:
                    entry = json.loads(line)
                except json.JSONDecodeError:
                    continue
                role = str(entry.get("role") or entry.get("author") or entry.get("type") or "").lower()
                if role and role not in ("assistant", "model", "agent", "response"):
                    continue
                txt = " ".join(_extract_text(entry).split())
                if txt and not txt.startswith("{"):
                    return txt[:135] + ("…" if len(txt) > 135 else "")
        except OSError:
            pass

    last_input = " ".join(str(payload.get("lastUserInput") or "").split())
    if last_input:
        return f"Concluído: {last_input[:115]}"
    return "Função concluída com sucesso"


def load_history() -> list[dict]:
    """Load the recent Antigravity task summaries list."""
    if HISTORY_FILE.exists():
        try:
            data = json.loads(HISTORY_FILE.read_text(encoding="utf-8"))
            if isinstance(data, list):
                return data[:MAX_HISTORY]
        except (OSError, json.JSONDecodeError):
            pass
    return []


def save_history(items: list[dict]) -> None:
    """Persist the recent summaries list."""
    try:
        HISTORY_FILE.parent.mkdir(parents=True, exist_ok=True)
        HISTORY_FILE.write_text(
            json.dumps(items[:MAX_HISTORY], ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
    except OSError:
        pass


def main() -> None:
    event = sys.argv[1] if len(sys.argv) > 1 else "Stop"
    raw = sys.stdin.read().strip()
    try:
        payload = json.loads(raw) if raw else {}
    except json.JSONDecodeError:
        payload = {}

    project = workspace_label(payload)
    now_hhmm = datetime.datetime.now().strftime("%H:%M")
    history = load_history()

    if event == "SessionStart":
        last_input = " ".join(str(payload.get("lastUserInput") or "").split())
        detail = last_input[:85] if last_input else f"Iniciada em {project}"
        history.insert(0, {"label": f"{now_hhmm} · {project}", "value": f"⚡ {detail}", "level": "ok"})
        save_history(history)
        post_json(
            "/api/push/antigravity",
            {
                "title": "Antigravity Live",
                "value": "Executando...",
                "sub": f"{project} · {now_hhmm}",
                "items": history[:MAX_HISTORY],
                "level": "ok",
                "icon": "⚡",
            },
        )
    elif event == "Stop":
        summary = extract_last_summary(payload)
        history.insert(0, {"label": f"{now_hhmm} · {project}", "value": summary, "level": "ok"})
        save_history(history)
        post_json(
            "/api/push/antigravity",
            {
                "title": "Antigravity Live",
                "value": summary[:64],
                "sub": f"{project} · {now_hhmm}",
                "items": history[:MAX_HISTORY],
                "level": "ok",
                "icon": "✅",
            },
        )
        post_json(
            "/api/notify",
            {
                "title": f"Antigravity · {project}",
                "text": summary,
                "level": "ok",
                "page": "work",
                "sound": True,
                "vibrate": True,
                "wake": True,
                "seconds": 6,
            },
        )

    print("{}")


if __name__ == "__main__":
    main()
