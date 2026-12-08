#!/usr/bin/env python3
"""Publish Mac SSD alerts, 95% Antigravity quota alerts, and live status to PhoneBox."""

import json
import os
import time
import urllib.error
import urllib.request
from pathlib import Path

PHONEBOX_BASE = "http://127.0.0.1:8765"
SSD_STATE_FILE = Path.home() / "Library/Caches/phonebox-ssd-alert.json"
QUOTA_STATE_FILE = Path.home() / "Library/Caches/phonebox-quota-alert.json"
HISTORY_FILE = Path.home() / "Library/Caches/phonebox-agy-history.json"
SSD_ALERT_PCT = 90.0
QUOTA_ALERT_PCT = 95.0
ALERT_COOLDOWN_SEC = 4 * 3600
QUOTA_COOLDOWN_SEC = 2 * 3600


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

    if pct >= SSD_ALERT_PCT:
        now = time.time()
        last_alert = 0.0
        last_pct = 0.0
        if SSD_STATE_FILE.exists():
            try:
                saved = json.loads(SSD_STATE_FILE.read_text(encoding="utf-8"))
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
                    "page": "system",
                    "sound": True,
                    "vibrate": True,
                    "wake": True,
                    "seconds": 8,
                },
            )
            SSD_STATE_FILE.parent.mkdir(parents=True, exist_ok=True)
            SSD_STATE_FILE.write_text(
                json.dumps({"lastAlert": now, "lastPct": pct}), encoding="utf-8"
            )


def check_antigravity() -> None:
    """Publish live Antigravity/Gemini status and trigger 95% quota alerts."""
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
        now = time.time()
        saved_q = {}
        if QUOTA_STATE_FILE.exists():
            try:
                saved_q = json.loads(QUOTA_STATE_FILE.read_text(encoding="utf-8"))
            except (OSError, json.JSONDecodeError):
                saved_q = {}

        for lim in agy_q.get("limits") or []:
            label = str(lim.get("label") or "Cota")
            pct = float(lim.get("percent", 0))
            if "Gemini" not in label:
                continue
            short_lbl = "5h" if "5-hour" in label else "Sem"
            rem = max(0.0, 100.0 - pct)
            quota_bits.append(f"{short_lbl}: {rem:.0f}%")

            if pct >= QUOTA_ALERT_PCT:
                reset_key = str(lim.get("resetsAt") or "")
                prev = saved_q.get(label) or {}
                prev_at = float(prev.get("at", 0))
                if prev.get("reset") != reset_key or now - prev_at >= QUOTA_COOLDOWN_SEC:
                    post_json(
                        "/api/notify",
                        {
                            "title": "Cota Antigravity acabando!",
                            "text": f"{label} atingiu {pct:.0f}% — hora de trocar de conta",
                            "level": "error",
                            "page": "ai",
                            "sound": True,
                            "vibrate": True,
                            "wake": True,
                            "seconds": 10,
                        },
                    )
                    saved_q[label] = {"at": now, "reset": reset_key, "pct": pct}
                    QUOTA_STATE_FILE.parent.mkdir(parents=True, exist_ok=True)
                    QUOTA_STATE_FILE.write_text(json.dumps(saved_q), encoding="utf-8")

    quota_str = " · ".join(quota_bits[:2]) if quota_bits else "Cota ativa"
    history = []
    if HISTORY_FILE.exists():
        try:
            loaded = json.loads(HISTORY_FILE.read_text(encoding="utf-8"))
            if isinstance(loaded, list):
                history = loaded[:5]
        except (OSError, json.JSONDecodeError):
            pass

    if busy:
        top = busy[0]
        model = top.get("model") or "Gemini"
        title = top.get("title") or "Processando"
        payload = {
            "title": "Antigravity Live",
            "value": f"Ativo ({len(busy)})",
            "sub": f"{model} · {title[:26]} · {quota_str}",
            "level": "ok",
            "icon": "⚡",
        }
        if history:
            payload["items"] = history
        post_json("/api/push/antigravity", payload)
    elif not history:
        post_json(
            "/api/push/antigravity",
            {
                "title": "Antigravity Live",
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
