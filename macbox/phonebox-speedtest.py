#!/usr/bin/env python3
"""Run a macOS networkQuality speed test and publish results to PhoneBox."""

import json
import subprocess
import urllib.error
import urllib.request

PHONEBOX_BASE = "http://127.0.0.1:8765"


def post_json(path: str, payload: dict, timeout: float = 3.0) -> None:
    """Send a JSON POST to the local PhoneBox agent, ignoring transient errors."""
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


def main() -> None:
    post_json(
        "/api/push/speedtest",
        {
            "title": "Internet (Speedtest)",
            "value": "Testando...",
            "sub": "Medindo download e upload",
            "level": "warn",
            "icon": "🌐",
        },
    )

    try:
        proc = subprocess.run(
            ["/usr/bin/networkQuality", "-c"],
            capture_output=True,
            text=True,
            timeout=60,
            check=False,
        )
    except Exception as exc:
        post_json(
            "/api/push/speedtest",
            {
                "title": "Internet (Speedtest)",
                "value": "Erro",
                "sub": str(exc)[:60],
                "level": "error",
                "icon": "⚠️",
            },
        )
        return

    if proc.returncode != 0 or not proc.stdout.strip():
        err = (proc.stderr or "Falha no networkQuality").strip().splitlines()[-1] if proc.stderr else "Falha"
        post_json(
            "/api/push/speedtest",
            {
                "title": "Internet (Speedtest)",
                "value": "Indisponível",
                "sub": err[:60],
                "level": "error",
                "icon": "⚠️",
            },
        )
        return

    try:
        data = json.loads(proc.stdout)
    except json.JSONDecodeError:
        post_json(
            "/api/push/speedtest",
            {
                "title": "Internet (Speedtest)",
                "value": "Erro JSON",
                "sub": "Resposta inválida",
                "level": "error",
                "icon": "⚠️",
            },
        )
        return

    dl_mbps = round(float(data.get("dl_throughput", 0)) / 1_000_000, 1)
    ul_mbps = round(float(data.get("ul_throughput", 0)) / 1_000_000, 1)
    rpm = int(round(float(data.get("responsiveness", 0))))
    iface = data.get("interface_name") or "Wi-Fi"
    base_rtt = data.get("base_rtt")
    rtt_text = f" · {round(float(base_rtt))} ms" if isinstance(base_rtt, (int, float)) else ""

    summary = f"↓ {dl_mbps} · ↑ {ul_mbps} Mbps"
    detail = f"{iface} · {rpm} RPM{rtt_text}"
    level = "ok" if dl_mbps >= 20 else ("warn" if dl_mbps >= 5 else "error")

    post_json(
        "/api/push/speedtest",
        {
            "title": "Internet (Speedtest)",
            "value": summary,
            "sub": detail,
            "level": level,
            "icon": "🚀",
        },
    )
    post_json(
        "/api/notify",
        {
            "title": "Speedtest concluído",
            "text": f"{summary} ({detail})",
            "level": level,
            "sound": True,
            "vibrate": True,
            "seconds": 6,
        },
    )


if __name__ == "__main__":
    main()
