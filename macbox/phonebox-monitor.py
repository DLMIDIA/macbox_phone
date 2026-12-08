#!/usr/bin/env python3
"""Publish Mac SSD capacity/alerts and live Antigravity/Gemini status to PhoneBox."""

import json
import os
import time
import urllib.error
import urllib.request
from pathlib import Path

PHONEBOX_BASE = "http://127.0.0.1:8765"
STATE_FILE = Path.home() / "Library/Caches/phonebox-ssd-alert.json"
ALERT_THRESHOLD_PCT = 90.0
ALERT_COOLDOWN_SEC = 4 * 3600


def get_json(path: str, timeout: float = 2.0) -> dict:
    """Fetch JSON from the local PhoneBox agent, returning {} on failure."""
    try:
        with urllib.request.urlopen(f"{PHONEBOX_BASE}{path}", timeout=timeout) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except (urllib.error.URLError, TimeoutError, json.JSONDecodeError, OSError):
        return {}


def post_json(path: str, payload: dict, timeout: float = 2.0) -> None:
    """Post JSON to the local PhoneBox agent, ignoring connection errors."""
    req = urllib.request.Request(
        f"{PHONEBOX_BASE}{path}",
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout):
            pass
    except (urllib.error.URLError, TimeoutError, OSError):
        pass


def check_ssd() -> None:
    """Read local disk usage via PhoneBox state (or statvfs fallback) and push SSD metrics."""
    state = get_json("/api/state")
    disks = (state.get("pc") or {}).get("disks") or []
    root_disk = next((d for d in disks if d.get("name") == "/"), None)

    if root_disk and root_disk.get("totalGb"):
        used_gb = float(root_disk["usedGb"])
        total_gb = float(root_disk["totalGb"])
    else:
        st = os.statvfs("/")
        total_gb = (st.f_blocks * st.f_frsize) / (1000 ** 3)
        free_gb_raw = (st.f_bavail * st.f_frsize) / (1000 ** 3)
        used_gb = max(0.0, total_gb - free_gb_raw)

    free_gb = max(0.0, total_gb - used_gb)
    pct = round((used_gb / total_gb) * 100.0, 1) if total_gb > 0 else 0.0
    level = "error" if pct >= 90 else ("warn" if pct >= 80 else "ok")

    extra = next((d for d in disks if d.get("name") != "/" and d.get("totalGb")), None)
    sub = f"{free_gb:.0f} GB livres ({used_gb:.0f}/{total_gb:.0f} GB)"
    if extra:
        ex_free = max(0.0, float(extra["totalGb"]) - float(extra["usedGb"]))
        sub = f"{free_gb:.0f} GB livres · {extra['name']}: {ex_free:.0f} GB livres"

    post_json(
        "/api/push/ssd",
        {
            "title": "SSD Mac (/)",
            "value": f"{pct:.0f}%",
            "progress": pct,
            "sub": sub,
            "level": level,
            "icon": "💾",
        },
    )

    if pct >= ALERT_THRESHOLD_PCT:
        now = time.time()
        last_alert = 0.0
        last_pct = 0.0
        if STATE_FILE.exists():
            try:
                saved = json.loads(STATE_FILE.read_text(encoding="utf-8"))
                last_alert = float(saved.get("lastAlert", 0))
                last_pct = float(saved.get("lastPct", 0))
            except (OSError, ValueError, json.JSONDecodeError):
                pass

        if now - last_alert >= ALERT_COOLDOWN_SEC or pct - last_pct >= 2.0:
            post_json(
                "/api/notify",
                {
                    "title": "SSD quase cheio",
                    "text": f"Disco principal em {pct:.0f}% ({free_gb:.0f} GB livres)",
                    "level": "error" if pct >= 95 else "warn",
                    "sound": True,
                    "vibrate": True,
                    "wake": True,
                    "seconds": 8,
                },
            )
            STATE_FILE.parent.mkdir(parents=True, exist_ok=True)
            STATE_FILE.write_text(
                json.dumps({"lastAlert": now, "lastPct": pct}), encoding="utf-8"
            )


def check_antigravity() -> None:
    """Publish live Antigravity/Gemini session & quota summary to /api/push/antigravity."""
    work = get_json("/api/work")
    quotas = get_json("/api/quotas")

    sessions = [s for s in (work.get("sessions") or []) if s.get("tool") == "antigravity"]
    busy = [s for s in sessions if s.get("status") == "busy"]

    agy_q = next(
        (p for p in (quotas.get("providers") or []) if p.get("id") == "antigravity"),
        None,
    )
    quota_bits = []
    if agy_q:
        for lim in (agy_q.get("limits") or [])[:2]:
            lbl = "5h" if "5-hour" in str(lim.get("label", "")) else "Sem"
            rem = max(0.0, 100.0 - float(lim.get("percent", 0)))
            quota_bits.append(f"{lbl}: {rem:.0f}%")
    quota_str = " · ".join(quota_bits) if quota_bits else "Cota ativa"

    if busy:
        top = busy[0]
        model = top.get("model") or "Gemini"
        title = top.get("title") or "Processando"
        post_json(
            "/api/push/antigravity",
            {
                "title": "Gemini / Antigravity",
                "value": f"Ativo ({len(busy)})",
                "sub": f"{model} · {title[:28]} · {quota_str}",
                "level": "ok",
                "icon": "⚡",
            },
        )
    else:
        post_json(
            "/api/push/antigravity",
            {
                "title": "Gemini / Antigravity",
                "value": "Pronto",
                "sub": f"{len(sessions)} sessões recentes · {quota_str}",
                "level": "ok",
                "icon": "🤖",
            },
        )


def main() -> None:
    if not get_json("/api/info"):
        return
    check_ssd()
    check_antigravity()


if __name__ == "__main__":
    main()
