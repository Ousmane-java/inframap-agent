#!/usr/bin/env python3
"""
InfraMap Agent v1.0.1

Agent léger qui envoie périodiquement :
- hostname / FQDN / IP
- OS / version
- métriques CPU / RAM / disque / uptime
vers l'API InfraMap : /api/v1/agent/heartbeat
"""

import os
import time
import socket
import platform
import requests

try:
    import psutil  # type: ignore
except ImportError:
    psutil = None


API_URL = os.environ.get("INFRAMAP_API_URL", "http://127.0.0.1:8000")
AGENT_TOKEN = os.environ.get("INFRAMAP_AGENT_TOKEN")
INTERVAL = int(os.environ.get("INFRAMAP_INTERVAL", "60"))  # en secondes

AGENT_VERSION = "1.0.1"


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


def get_cpu_model() -> str:
    try:
        system = platform.system()
        if system == "Linux":
            try:
                with open("/proc/cpuinfo", "r", encoding="utf-8") as f:
                    for line in f:
                        if "model name" in line:
                            return line.split(":", 1)[1].strip()
            except Exception:
                pass
        return platform.processor() or "unknown"
    except Exception:
        return "unknown"


def build_metrics():
    """
    Construit un dictionnaire de métriques système.
    Si psutil n'est pas disponible, on renvoie des valeurs None.
    """
    metrics = {
        "cpu_count": None,
        "cpu_model": None,
        "load_1": None,
        "load_5": None,
        "load_15": None,
        "ram_total_mb": None,
        "ram_used_mb": None,
        "ram_percent": None,
        "disk_total_gb": None,
        "disk_used_gb": None,
        "disk_percent": None,
        "uptime_seconds": None,
    }

    if psutil is None:
        return metrics

    try:
        metrics["cpu_count"] = psutil.cpu_count(logical=True)
        metrics["cpu_model"] = get_cpu_model()

        # Load average (Linux / Unix)
        try:
            load1, load5, load15 = psutil.getloadavg()  # type: ignore[attr-defined]
            metrics["load_1"] = float(load1)
            metrics["load_5"] = float(load5)
            metrics["load_15"] = float(load15)
        except (AttributeError, OSError):
            pass

        # RAM
        vm = psutil.virtual_memory()
        metrics["ram_total_mb"] = int(vm.total / (1024 * 1024))
        metrics["ram_used_mb"] = int(vm.used / (1024 * 1024))
        metrics["ram_percent"] = float(vm.percent)

        # Disque root
        du = psutil.disk_usage("/")
        metrics["disk_total_gb"] = int(du.total / (1024 * 1024 * 1024))
        metrics["disk_used_gb"] = int(du.used / (1024 * 1024 * 1024))
        metrics["disk_percent"] = float(du.percent)

        # Uptime
        boot_ts = psutil.boot_time()
        metrics["uptime_seconds"] = int(time.time() - boot_ts)

    except Exception:
        # En cas d'erreur, on garde simplement None pour éviter de crasher l'agent
        pass

    return metrics


def build_payload():
    hostname = socket.gethostname()
    fqdn = socket.getfqdn()
    ip = get_primary_ip()
    os_name = platform.system()
    os_version = platform.release()

    metrics = build_metrics()

    payload = {
        "agent_token": AGENT_TOKEN,
        "hostname": hostname,
        "primary_ip": ip,
        "fqdn": fqdn,
        "os_name": os_name,
        "os_version": os_version,
        "agent_version": AGENT_VERSION,
    }

    payload.update(metrics)
    return payload


def main():
    url = API_URL.rstrip("/") + "/api/v1/agent/heartbeat"
    print(f"[InfraMap Agent] Envoi de heartbeat vers {url} toutes les {INTERVAL}s")
    if psutil is None:
        print(
            "[InfraMap Agent] Warning: psutil non installé, seules les infos de base seront remontées.\n"
            "  -> Sur Debian/Ubuntu : sudo apt install -y python3-psutil\n"
            "  -> Ou : pip install psutil"
        )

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
    
