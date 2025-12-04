#!/usr/bin/env python3
import os
import time
import socket
import platform
import requests


API_URL = os.environ.get("INFRAMAP_API_URL", "http://127.0.0.1:8000")
AGENT_TOKEN = os.environ.get("INFRAMAP_AGENT_TOKEN")
INTERVAL = int(os.environ.get("INFRAMAP_INTERVAL", "60"))  # en secondes

if not AGENT_TOKEN:
    raise SystemExit("INFRAMAP_AGENT_TOKEN doit être défini dans l'environnement")


def get_primary_ip() -> str:
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(("8.8.8.8", 80))
        ip = s.getsockname()[0]
        s.close()
        return ip
    except Exception:
        return "unknown"


def build_payload():
    hostname = socket.gethostname()
    fqdn = socket.getfqdn()
    ip = get_primary_ip()
    os_name = platform.system()
    os_version = platform.release()
    agent_version = "0.1.0"

    return {
        "agent_token": AGENT_TOKEN,
        "hostname": hostname,
        "primary_ip": ip,
        "fqdn": fqdn,
        "os_name": os_name,
        "os_version": os_version,
        "agent_version": agent_version,
    }


def main():
    url = API_URL.rstrip("/") + "/api/v1/agent/heartbeat"
    print(f"[InfraMap Agent] Envoi de heartbeat vers {url} toutes les {INTERVAL}s")
    while True:
        payload = build_payload()
        try:
            resp = requests.post(url, json=payload, timeout=5)
            if resp.status_code == 200:
                print("[InfraMap Agent] Heartbeat OK")
            else:
                print(
                    f"[InfraMap Agent] Erreur heartbeat: {resp.status_code} {resp.text}"
                )
        except Exception as e:
            print(f"[InfraMap Agent] Exception: {e}")
        time.sleep(INTERVAL)


if __name__ == "__main__":
    main()
# agent version 1.0.1
