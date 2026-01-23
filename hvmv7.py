#!/usr/bin/env python3
# ============================================
# hvm_final.py
# Full LXC VPS Panel Backend
# ============================================

import os
import random
import subprocess
from flask import Flask, request, jsonify

# ---------------- CONFIG ----------------

SERVER_IP = "127.0.0.1"          # apna public IP daalna
BACKUP_DIR = "/opt/vps_backups"
PUBLIC_BRIDGE = "br0"
NAT_BRIDGE = "lxdbr0"

os.makedirs(BACKUP_DIR, exist_ok=True)

app = Flask(__name__)

# ---------------- DEMO IP POOL ----------------
# Production me DB lagana

IP_POOL = [
    {"ip": "103.10.10.10", "used": False},
    {"ip": "103.10.10.11", "used": False},
]

# ---------------- LXC HELPER ----------------

def run_lxc(cmd):
    try:
        r = subprocess.run(
            ["lxc"] + cmd,
            capture_output=True,
            text=True,
            check=True
        )
        return True, r.stdout.strip()
    except subprocess.CalledProcessError as e:
        return False, e.stderr.strip()

# ---------------- VPS CREATE ----------------

def create_vps(name, cpu, ram_mb, disk_gb):
    ok, out = run_lxc(["launch", "images:ubuntu/22.04", name])
    if not ok:
        return False, out

    run_lxc(["config", "set", name, "limits.cpu", str(cpu)])
    run_lxc(["config", "set", name, "limits.memory", f"{ram_mb}MB"])
    run_lxc(["config", "device", "override", name, "root", f"size={disk_gb}GB"])

    return True, "VPS Created"

# ---------------- NETWORK ----------------

def get_free_ip():
    for ip in IP_POOL:
        if not ip["used"]:
            return ip
    return None

def attach_public_ip(name, ip):
    run_lxc([
        "config", "device", "add", name, "eth1", "nic",
        "nictype=bridged",
        f"parent={PUBLIC_BRIDGE}",
        "name=eth1"
    ])

    run_lxc([
        "exec", name, "--",
        "ip", "addr", "add", f"{ip}/24", "dev", "eth1"
    ])

    return True

def attach_nat(name):
    return run_lxc([
        "config", "device", "add", name, "eth0", "nic",
        "nictype=bridged",
        f"parent={NAT_BRIDGE}",
        "name=eth0"
    ])

# ---------------- BACKUP ----------------

def backup_path(name):
    return f"{BACKUP_DIR}/{name}.tar.gz"

def create_backup(name):
    path = backup_path(name)

    # limit = 1
    if os.path.exists(path):
        os.remove(path)

    return run_lxc(["export", name, path])

def restore_backup(name):
    path = backup_path(name)

    if not os.path.exists(path):
        return False, "Backup not found"

    run_lxc(["delete", name, "--force"])
    return run_lxc(["import", path])

# ---------------- LIVE STATS ----------------

def get_stats(name):
    return run_lxc(["info", name, "--resources"])

# ---------------- WEB CONSOLE ----------------

def start_console(name):
    port = random.randint(20000, 40000)
    cmd = f"ttyd -p {port} lxc exec {name} -- bash"
    subprocess.Popen(cmd, shell=True)
    return f"http://{SERVER_IP}:{port}"

# ---------------- API ROUTES ----------------

@app.route("/api/create_vps", methods=["POST"])
def api_create_vps():
    data = request.json

    name = data.get("name")
    cpu = int(data.get("cpu", 1))
    ram = int(data.get("ram", 1024))
    disk = int(data.get("disk", 10))

    ok, msg = create_vps(name, cpu, ram, disk)
    if not ok:
        return jsonify({"error": msg}), 500

    # Auto Network
    ip = get_free_ip()
    if ip:
        attach_public_ip(name, ip["ip"])
        ip["used"] = True
        network = f"public ({ip['ip']})"
    else:
        attach_nat(name)
        network = "nat"

    return jsonify({
        "status": "created",
        "vps": name,
        "network": network
    })

@app.route("/api/backup/<name>")
def api_backup(name):
    ok, msg = create_backup(name)
    return jsonify({"success": ok, "message": msg})

@app.route("/api/restore/<name>")
def api_restore(name):
    ok, msg = restore_backup(name)
    return jsonify({"success": ok, "message": msg})

@app.route("/api/stats/<name>")
def api_stats(name):
    ok, out = get_stats(name)
    if not ok:
        return jsonify({"error": out}), 500
    return jsonify({"stats": out})

@app.route("/api/console/<name>")
def api_console(name):
    url = start_console(name)
    return jsonify({"url": url})

@app.route("/")
def index():
    return """
    <h2>LXC VPS Panel Running ✅</h2>
    <p>Use API endpoints.</p>
    """

# ---------------- MAIN ----------------

if __name__ == "__main__":
    print("🚀 LXC VPS Panel Started")
    print("Open: http://0.0.0.0:5000")
    app.run(host="0.0.0.0", port=5000, debug=True)
