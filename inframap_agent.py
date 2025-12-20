#!/usr/bin/env python3
"""
InfraMap Agent v1.1.0

Agent léger qui envoie périodiquement :
- hostname / FQDN / IP
- OS / distribution / kernel / archi
- métriques CPU / RAM / swap / disque / uptime / nb de processus
- infos réseau (interfaces principales)
vers l'API InfraMap : /api/v1/agent/heartbeat
"""

import os
import time
import socket
import platform
import subprocess
from typing import Any, Dict, List, Optional

import requests

try:
    import psutil  # type: ignore
except ImportError:
    psutil = None

API_URL = os.environ.get("INFRAMAP_API_URL", "http://127.0.0.1:8000")
AGENT_TOKEN = os.environ.get("INFRAMAP_AGENT_TOKEN")
INTERVAL = int(os.environ.get("INFRAMAP_INTERVAL", "60"))  # en secondes

AGENT_VERSION = "1.1.0"


if not AGENT_TOKEN:
    raise SystemExit(
        "INFRAMAP_AGENT_TOKEN doit être défini (export INFRAMAP_AGENT_TOKEN=...)"
    )


def get_primary_ip() -> str:
    """Détermine l'IP principale sortante (vers 8.8.8.8)."""
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(("8.8.8.8", 80))
        ip = s.getsockname()[0]
        s.close()
        return ip
    except Exception:
        return "unknown"


def get_cpu_model() -> str:
    """Récupère un nom de CPU le plus précis possible."""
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


def get_linux_distribution() -> Dict[str, Optional[str]]:
    """
    Retourne un dict avec 'distro_name' et 'distro_version' pour Linux.
    Sur d'autres OS, renvoie None/None.
    """
    name: Optional[str] = None
    version: Optional[str] = None

    if platform.system() == "Linux":
        try:
            with open("/etc/os-release", "r", encoding="utf-8") as f:
                for line in f:
                    if line.startswith("PRETTY_NAME="):
                        # PRETTY_NAME="Ubuntu 22.04.5 LTS"
                        val = line.split("=", 1)[1].strip().strip('"')
                        name = val
                    elif line.startswith("VERSION_ID="):
                        val = line.split("=", 1)[1].strip().strip('"')
                        version = val
        except FileNotFoundError:
            # Fallback simple
            try:
                name = platform.system()
                version = platform.release()
            except Exception:
                pass

    return {"distro_name": name, "distro_version": version}


def detect_virtualization() -> Optional[str]:
    """
    Essaie de détecter le type de virtualisation (kvm, vmware, virtualbox, xen, hyper-v, etc.).
    Si rien de fiable n'est trouvé, retourne 'unknown'.
    """
    # 1) systemd-detect-virt si dispo
    try:
        out = subprocess.check_output(
            ["systemd-detect-virt", "--quiet", "--print"],
            stderr=subprocess.DEVNULL,
        )
        vt = out.decode("utf-8", errors="ignore").strip()
        if vt:
            return vt
    except Exception:
        pass

    # 2) Lecture DMI (souvent parlant sur VM)
    try:
        with open("/sys/class/dmi/id/product_name", "r", encoding="utf-8") as f:
            name = f.read().strip().lower()
            for key in ("kvm", "vmware", "virtualbox", "qemu", "xen", "hyper-v"):
                if key in name:
                    return key
    except Exception:
        pass

    return "unknown"


def build_metrics() -> Dict[str, Any]:
    """
    Construit un dictionnaire de métriques système.
    Si psutil n'est pas disponible, on renvoie des valeurs None.
    """
    metrics: Dict[str, Any] = {
        "cpu_count": None,
        "cpu_model": None,
        "load_1": None,
        "load_5": None,
        "load_15": None,
        "ram_total_mb": None,
        "ram_used_mb": None,
        "ram_percent": None,
        "swap_total_mb": None,
        "swap_used_mb": None,
        "swap_percent": None,
        "disk_total_gb": None,
        "disk_used_gb": None,
        "disk_percent": None,
        "uptime_seconds": None,
        "process_count": None,
        "network_interfaces": None,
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

        # Swap
        sw = psutil.swap_memory()
        metrics["swap_total_mb"] = int(sw.total / (1024 * 1024))
        metrics["swap_used_mb"] = int(sw.used / (1024 * 1024))
        metrics["swap_percent"] = float(sw.percent)

        # Disque root
        du = psutil.disk_usage("/")
        metrics["disk_total_gb"] = int(du.total / (1024 * 1024 * 1024))
        metrics["disk_used_gb"] = int(du.used / (1024 * 1024 * 1024))
        metrics["disk_percent"] = float(du.percent)

        # Uptime
        boot_ts = psutil.boot_time()
        metrics["uptime_seconds"] = int(time.time() - boot_ts)

        # Processus
        try:
            metrics["process_count"] = len(psutil.pids())
        except Exception:
            pass

        # Réseau: interfaces principales
        try:
            if_addrs = psutil.net_if_addrs()
            if_stats = psutil.net_if_stats()
            nic_list: List[Dict[str, Any]] = []

            for name, addrs in if_addrs.items():
                stat = if_stats.get(name)
                is_up = bool(stat.isup) if stat else None
                ipv4 = None
                ipv6 = None
                mac = None

                for a in addrs:
                    if a.family == socket.AF_INET:
                        ipv4 = a.address
                    elif a.family == socket.AF_INET6:
                        ipv6 = a.address
                    elif a.family == getattr(socket, "AF_PACKET", None) or str(
                        a.family
                    ) == "AddressFamily.AF_LINK":
                        mac = a.address

                nic_list.append(
                    {
                        "name": name,
                        "ipv4": ipv4,
                        "ipv6": ipv6,
                        "mac": mac,
                        "is_up": is_up,
                    }
                )

            metrics["network_interfaces"] = nic_list
        except Exception:
            pass

    except Exception:
        # En cas d'erreur, on garde simplement None pour éviter de crasher l'agent
        pass

    return metrics


def build_payload() -> Dict[str, Any]:
    hostname = socket.gethostname()
    fqdn = socket.getfqdn()
    ip = get_primary_ip()
    os_name = platform.system()
    os_version = platform.release()
    architecture = platform.machine() or None
    kernel_version = platform.release()

    distro_info = get_linux_distribution()
    virt_type = detect_virtualization()

    metrics = build_metrics()

    payload: Dict[str, Any] = {
        "agent_token": AGENT_TOKEN,
        "hostname": hostname,
        "primary_ip": ip,
        "fqdn": fqdn,
        "os_name": os_name,
        "os_version": os_version,
        "agent_version": AGENT_VERSION,
        "architecture": architecture,
        "kernel_version": kernel_version,
        "distro_name": distro_info.get("distro_name"),
        "distro_version": distro_info.get("distro_version"),
        "virt_type": virt_type,
    }

    payload.update(metrics)
    return payload


def main() -> None:
    url = API_URL.rstrip("/") + "/api/v1/agent/heartbeat"
    print(
        f"[InfraMap Agent] Démarrage v{AGENT_VERSION}\n"
        f"  API URL     : {url}\n"
        f"  Intervalle  : {INTERVAL}s\n"
        f"  Hostname    : {socket.gethostname()}\n"
    )
    if psutil is None:
        print(
            "[InfraMap Agent] Warning: psutil non installé, seules les infos de base seront remontées.\n"
            "  -> Sur Debian/Ubuntu : sudo apt update && sudo apt install -y python3-psutil\n"
            "  -> Ou : pip install psutil\n"
        )

    session = requests.Session()
    session.headers.update({"User-Agent": f"InfraMapAgent/{AGENT_VERSION}"})

    while True:
        payload = build_payload()
        try:
            resp = session.post(url, json=payload, timeout=5)
            if resp.status_code == 200:
                print("[InfraMap Agent] Heartbeat OK")
            else:
                print(
                    f"[InfraMap Agent] Erreur heartbeat: {resp.status_code} {resp.text}"
                )
        except requests.ConnectionError as e:
            print(
                f"[InfraMap Agent] Connexion impossible à {url}. "
                f"Vérifiez que le backend écoute bien et que l'URL est correcte. Détail: {e}"
            )
        except Exception as e:
            print(f"[InfraMap Agent] Exception: {e}")
        time.sleep(INTERVAL)


if __name__ == "__main__":
    main()
