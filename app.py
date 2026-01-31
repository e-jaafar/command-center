#!/usr/bin/env python3
"""
Command Center - Dashboard centralisé pour Raspberry Pi
Gère les bots Discord, monitoring système et Network Sentinel
v2.0 - Avec historique, notifications et actions rapides
"""

import json
import subprocess
import time
import os
import threading
import sqlite3
from datetime import datetime, timedelta
from flask import Flask, render_template, jsonify, Response, request
import psutil

app = Flask(__name__)

# Configuration
NETWORK_SENTINEL_URL = "http://localhost:8000"
PM2_PATH = "/usr/bin/pm2"
DATA_DIR = "/home/Jaafar/Desktop/command-center/data"
DB_PATH = f"{DATA_DIR}/metrics.db"

# Network Sentinel auth
SENTINEL_TOKEN = None

def get_sentinel_token():
    """Get or refresh Network Sentinel auth token"""
    global SENTINEL_TOKEN
    if SENTINEL_TOKEN:
        return SENTINEL_TOKEN
    
    try:
        import urllib.request
        data = json.dumps({"username": "admin", "password": "sentinel"}).encode('utf-8')
        req = urllib.request.Request(
            f"{NETWORK_SENTINEL_URL}/api/auth/login",
            data=data,
            headers={'Content-Type': 'application/json'}
        )
        with urllib.request.urlopen(req, timeout=5) as response:
            result = json.loads(response.read())
            SENTINEL_TOKEN = result.get('access_token')
            return SENTINEL_TOKEN
    except:
        return None

def sentinel_request(endpoint, timeout=5):
    """Make authenticated request to Network Sentinel"""
    import urllib.request
    token = get_sentinel_token()
    
    headers = {}
    if token:
        headers['Authorization'] = f'Bearer {token}'
    
    req = urllib.request.Request(
        f"{NETWORK_SENTINEL_URL}{endpoint}",
        headers=headers
    )
    
    with urllib.request.urlopen(req, timeout=timeout) as response:
        return json.loads(response.read())

# Seuils d'alerte
ALERT_THRESHOLDS = {
    "cpu_percent": 90,
    "memory_percent": 90,
    "swap_percent": 80,
    "temperature": 70,
    "disk_percent": 90
}

# État global pour les notifications
notification_state = {
    "last_alerts": {},
    "bot_states": {},
    "discord_webhook": None
}

# =============================================================================
# DATABASE - Historique des métriques
# =============================================================================

def init_db():
    """Initialise la base de données SQLite"""
    os.makedirs(DATA_DIR, exist_ok=True)
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    
    # Table des métriques système
    c.execute('''
        CREATE TABLE IF NOT EXISTS metrics (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            timestamp DATETIME DEFAULT CURRENT_TIMESTAMP,
            cpu_percent REAL,
            memory_percent REAL,
            swap_percent REAL,
            temperature REAL,
            disk_percent REAL,
            load_1min REAL,
            network_sent INTEGER,
            network_recv INTEGER
        )
    ''')
    
    # Table des alertes
    c.execute('''
        CREATE TABLE IF NOT EXISTS alerts (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            timestamp DATETIME DEFAULT CURRENT_TIMESTAMP,
            type TEXT,
            message TEXT,
            severity TEXT,
            notified INTEGER DEFAULT 0
        )
    ''')
    
    # Table de configuration
    c.execute('''
        CREATE TABLE IF NOT EXISTS config (
            key TEXT PRIMARY KEY,
            value TEXT
        )
    ''')
    
    # Table historique des bots
    c.execute('''
        CREATE TABLE IF NOT EXISTS bot_history (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            timestamp DATETIME DEFAULT CURRENT_TIMESTAMP,
            bot_name TEXT,
            status TEXT,
            cpu REAL,
            memory REAL,
            restarts INTEGER
        )
    ''')
    
    # Index pour les requêtes temporelles
    c.execute('CREATE INDEX IF NOT EXISTS idx_metrics_timestamp ON metrics(timestamp)')
    c.execute('CREATE INDEX IF NOT EXISTS idx_alerts_timestamp ON alerts(timestamp)')
    c.execute('CREATE INDEX IF NOT EXISTS idx_bot_history_timestamp ON bot_history(timestamp)')
    
    conn.commit()
    conn.close()

def save_metrics(stats):
    """Sauvegarde les métriques dans la DB"""
    try:
        conn = sqlite3.connect(DB_PATH)
        c = conn.cursor()
        c.execute('''
            INSERT INTO metrics (cpu_percent, memory_percent, swap_percent, temperature, 
                                disk_percent, load_1min, network_sent, network_recv)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        ''', (
            stats['cpu']['percent'],
            stats['memory']['percent'],
            stats['swap']['percent'],
            stats['cpu']['temperature'],
            stats['disk']['root']['percent'],
            stats['cpu']['load_avg']['1min'],
            stats['network']['bytes_sent'],
            stats['network']['bytes_recv']
        ))
        conn.commit()
        conn.close()
    except Exception as e:
        print(f"Error saving metrics: {e}")

def get_metrics_history(hours=24):
    """Récupère l'historique des métriques"""
    try:
        conn = sqlite3.connect(DB_PATH)
        c = conn.cursor()
        
        since = datetime.utcnow() - timedelta(hours=hours)
        c.execute('''
            SELECT timestamp, cpu_percent, memory_percent, swap_percent, 
                   temperature, disk_percent, load_1min
            FROM metrics 
            WHERE timestamp > ?
            ORDER BY timestamp ASC
        ''', (since.strftime('%Y-%m-%d %H:%M:%S'),))
        
        rows = c.fetchall()
        conn.close()
        
        return [{
            'timestamp': row[0],
            'cpu': row[1],
            'memory': row[2],
            'swap': row[3],
            'temperature': row[4],
            'disk': row[5],
            'load': row[6]
        } for row in rows]
    except Exception as e:
        print(f"Error getting metrics history: {e}")
        return []

def cleanup_old_metrics():
    """Supprime les métriques de plus de 7 jours"""
    try:
        conn = sqlite3.connect(DB_PATH)
        c = conn.cursor()
        week_ago = datetime.utcnow() - timedelta(days=7)
        c.execute('DELETE FROM metrics WHERE timestamp < ?', (week_ago.strftime('%Y-%m-%d %H:%M:%S'),))
        c.execute('DELETE FROM alerts WHERE timestamp < ?', (week_ago.strftime('%Y-%m-%d %H:%M:%S'),))
        c.execute('DELETE FROM bot_history WHERE timestamp < ?', (week_ago.strftime('%Y-%m-%d %H:%M:%S'),))
        conn.commit()
        conn.close()
    except Exception as e:
        print(f"Error cleaning up metrics: {e}")

def save_bot_history(bots):
    """Sauvegarde l'état des bots dans l'historique"""
    try:
        conn = sqlite3.connect(DB_PATH)
        c = conn.cursor()
        for bot in bots:
            c.execute('''
                INSERT INTO bot_history (bot_name, status, cpu, memory, restarts)
                VALUES (?, ?, ?, ?, ?)
            ''', (
                bot.get('name', 'unknown'),
                bot.get('status', 'unknown'),
                bot.get('cpu', 0),
                bot.get('memory', 0),
                bot.get('restarts', 0)
            ))
        conn.commit()
        conn.close()
    except Exception as e:
        print(f"Error saving bot history: {e}")

def get_bot_history(hours=24):
    """Récupère l'historique des bots"""
    try:
        conn = sqlite3.connect(DB_PATH)
        c = conn.cursor()
        
        since = datetime.utcnow() - timedelta(hours=hours)
        c.execute('''
            SELECT timestamp, bot_name, status, cpu, memory, restarts
            FROM bot_history 
            WHERE timestamp > ?
            ORDER BY timestamp ASC
        ''', (since.strftime('%Y-%m-%d %H:%M:%S'),))
        
        rows = c.fetchall()
        conn.close()
        
        # Organiser par bot
        bots_data = {}
        for row in rows:
            bot_name = row[1]
            if bot_name not in bots_data:
                bots_data[bot_name] = []
            bots_data[bot_name].append({
                'timestamp': row[0],
                'status': row[2],
                'cpu': row[3],
                'memory': row[4],
                'restarts': row[5]
            })
        
        return bots_data
    except Exception as e:
        print(f"Error getting bot history: {e}")
        return {}

# =============================================================================
# NOTIFICATIONS
# =============================================================================

def save_alert(alert_type, message, severity="warning"):
    """Sauvegarde une alerte dans la DB"""
    try:
        conn = sqlite3.connect(DB_PATH)
        c = conn.cursor()
        c.execute('''
            INSERT INTO alerts (type, message, severity)
            VALUES (?, ?, ?)
        ''', (alert_type, message, severity))
        conn.commit()
        conn.close()
    except Exception as e:
        print(f"Error saving alert: {e}")

def get_alerts(limit=50):
    """Récupère les alertes récentes"""
    try:
        conn = sqlite3.connect(DB_PATH)
        c = conn.cursor()
        c.execute('''
            SELECT timestamp, type, message, severity
            FROM alerts 
            ORDER BY timestamp DESC
            LIMIT ?
        ''', (limit,))
        
        rows = c.fetchall()
        conn.close()
        
        return [{
            'timestamp': row[0],
            'type': row[1],
            'message': row[2],
            'severity': row[3]
        } for row in rows]
    except Exception as e:
        print(f"Error getting alerts: {e}")
        return []

def get_discord_webhook():
    """Récupère le webhook Discord depuis la config"""
    try:
        conn = sqlite3.connect(DB_PATH)
        c = conn.cursor()
        c.execute('SELECT value FROM config WHERE key = ?', ('discord_webhook',))
        row = c.fetchone()
        conn.close()
        return row[0] if row else None
    except:
        return None

def set_discord_webhook(webhook_url):
    """Sauvegarde le webhook Discord"""
    try:
        conn = sqlite3.connect(DB_PATH)
        c = conn.cursor()
        c.execute('''
            INSERT OR REPLACE INTO config (key, value)
            VALUES (?, ?)
        ''', ('discord_webhook', webhook_url))
        conn.commit()
        conn.close()
        return True
    except:
        return False

def send_discord_notification(title, message, color=16711680):
    """Envoie une notification Discord"""
    webhook_url = get_discord_webhook()
    if not webhook_url:
        return False
    
    try:
        import urllib.request
        payload = json.dumps({
            "embeds": [{
                "title": f"🚨 {title}",
                "description": message,
                "color": color,
                "timestamp": datetime.utcnow().isoformat(),
                "footer": {"text": "Command Center"}
            }]
        }).encode('utf-8')
        
        req = urllib.request.Request(webhook_url, data=payload, headers={
            'Content-Type': 'application/json',
            'User-Agent': 'CommandCenter/2.0'
        })
        urllib.request.urlopen(req, timeout=5)
        return True
    except Exception as e:
        print(f"Discord notification error: {e}")
        return False

def check_and_notify(stats, bots):
    """Vérifie les seuils et envoie des notifications si nécessaire"""
    now = time.time()
    cooldown = 300  # 5 minutes entre les alertes du même type
    
    alerts_to_send = []
    
    # Check CPU
    if stats['cpu']['percent'] >= ALERT_THRESHOLDS['cpu_percent']:
        key = 'cpu_high'
        if key not in notification_state['last_alerts'] or \
           now - notification_state['last_alerts'][key] > cooldown:
            alerts_to_send.append({
                'type': key,
                'title': 'CPU Critique',
                'message': f"CPU à {stats['cpu']['percent']:.1f}%",
                'severity': 'critical',
                'color': 16711680  # Rouge
            })
            notification_state['last_alerts'][key] = now
    
    # Check Memory
    if stats['memory']['percent'] >= ALERT_THRESHOLDS['memory_percent']:
        key = 'memory_high'
        if key not in notification_state['last_alerts'] or \
           now - notification_state['last_alerts'][key] > cooldown:
            alerts_to_send.append({
                'type': key,
                'title': 'Mémoire Critique',
                'message': f"RAM à {stats['memory']['percent']:.1f}%",
                'severity': 'critical',
                'color': 16711680
            })
            notification_state['last_alerts'][key] = now
    
    # Check Temperature
    if stats['cpu']['temperature'] and stats['cpu']['temperature'] >= ALERT_THRESHOLDS['temperature']:
        key = 'temp_high'
        if key not in notification_state['last_alerts'] or \
           now - notification_state['last_alerts'][key] > cooldown:
            alerts_to_send.append({
                'type': key,
                'title': 'Température Élevée',
                'message': f"CPU à {stats['cpu']['temperature']:.1f}°C",
                'severity': 'warning',
                'color': 16744448  # Orange
            })
            notification_state['last_alerts'][key] = now
    
    # Check Swap
    if stats['swap']['percent'] >= ALERT_THRESHOLDS['swap_percent']:
        key = 'swap_high'
        if key not in notification_state['last_alerts'] or \
           now - notification_state['last_alerts'][key] > cooldown:
            alerts_to_send.append({
                'type': key,
                'title': 'Swap Élevé',
                'message': f"Swap à {stats['swap']['percent']:.1f}%",
                'severity': 'warning',
                'color': 16744448
            })
            notification_state['last_alerts'][key] = now
    
    # Check Bots
    if isinstance(bots, list):
        for bot in bots:
            bot_name = bot.get('name', 'unknown')
            bot_status = bot.get('status', 'unknown')
            prev_status = notification_state['bot_states'].get(bot_name)
            
            # Bot crashed
            if prev_status == 'online' and bot_status != 'online':
                key = f'bot_crash_{bot_name}'
                alerts_to_send.append({
                    'type': key,
                    'title': 'Bot Crash',
                    'message': f"**{bot_name}** est passé de online à {bot_status}",
                    'severity': 'critical',
                    'color': 16711680
                })
            
            # Bot recovered
            elif prev_status and prev_status != 'online' and bot_status == 'online':
                key = f'bot_recover_{bot_name}'
                alerts_to_send.append({
                    'type': key,
                    'title': 'Bot Récupéré',
                    'message': f"**{bot_name}** est de nouveau online",
                    'severity': 'info',
                    'color': 65280  # Vert
                })
            
            notification_state['bot_states'][bot_name] = bot_status
    
    # Send alerts
    for alert in alerts_to_send:
        save_alert(alert['type'], alert['message'], alert['severity'])
        send_discord_notification(alert['title'], alert['message'], alert['color'])

# =============================================================================
# SYSTEM MONITORING APIs
# =============================================================================

def get_cpu_temp():
    """Récupère la température du CPU"""
    try:
        result = subprocess.run(['vcgencmd', 'measure_temp'], capture_output=True, text=True)
        if result.returncode == 0:
            temp = result.stdout.replace("temp=", "").replace("'C\n", "")
            return float(temp)
    except:
        pass
    try:
        with open('/sys/class/thermal/thermal_zone0/temp', 'r') as f:
            return int(f.read()) / 1000.0
    except:
        return None

def get_throttle_status():
    """Vérifie le status de throttling du Pi"""
    try:
        result = subprocess.run(['vcgencmd', 'get_throttled'], capture_output=True, text=True)
        if result.returncode == 0:
            hex_val = result.stdout.strip().split('=')[1]
            val = int(hex_val, 16)
            return {
                "raw": hex_val,
                "under_voltage_now": bool(val & 0x1),
                "freq_capped_now": bool(val & 0x2),
                "throttled_now": bool(val & 0x4),
                "soft_temp_limit_now": bool(val & 0x8),
                "under_voltage_occurred": bool(val & 0x10000),
                "freq_capped_occurred": bool(val & 0x20000),
                "throttled_occurred": bool(val & 0x40000),
                "soft_temp_limit_occurred": bool(val & 0x80000),
            }
    except:
        pass
    return None

def get_system_stats():
    """Récupère toutes les stats système"""
    cpu_percent = psutil.cpu_percent(interval=0.5)
    cpu_freq = psutil.cpu_freq()
    cpu_count = psutil.cpu_count()
    
    mem = psutil.virtual_memory()
    swap = psutil.swap_memory()
    
    disk_root = psutil.disk_usage('/')
    disk_hdd = None
    try:
        disk_hdd = psutil.disk_usage('/mnt/jaaf_hdd')
    except:
        pass
    
    net = psutil.net_io_counters()
    
    boot_time = datetime.fromtimestamp(psutil.boot_time())
    uptime = datetime.now() - boot_time
    uptime_str = f"{uptime.days}j {uptime.seconds // 3600}h {(uptime.seconds % 3600) // 60}m"
    
    load = os.getloadavg()
    
    return {
        "timestamp": datetime.now().isoformat(),
        "cpu": {
            "percent": cpu_percent,
            "frequency": cpu_freq.current if cpu_freq else None,
            "cores": cpu_count,
            "temperature": get_cpu_temp(),
            "load_avg": {
                "1min": round(load[0], 2),
                "5min": round(load[1], 2),
                "15min": round(load[2], 2)
            }
        },
        "memory": {
            "total": mem.total,
            "used": mem.used,
            "available": mem.available,
            "percent": mem.percent,
            "total_gb": round(mem.total / (1024**3), 1),
            "used_gb": round(mem.used / (1024**3), 1)
        },
        "swap": {
            "total": swap.total,
            "used": swap.used,
            "percent": swap.percent,
            "total_mb": round(swap.total / (1024**2), 0),
            "used_mb": round(swap.used / (1024**2), 0)
        },
        "disk": {
            "root": {
                "total": disk_root.total,
                "used": disk_root.used,
                "free": disk_root.free,
                "percent": disk_root.percent,
                "total_gb": round(disk_root.total / (1024**3), 1),
                "used_gb": round(disk_root.used / (1024**3), 1)
            },
            "hdd": {
                "total_tb": round(disk_hdd.total / (1024**4), 2) if disk_hdd else None,
                "used_tb": round(disk_hdd.used / (1024**4), 2) if disk_hdd else None,
                "percent": disk_hdd.percent if disk_hdd else None
            } if disk_hdd else None
        },
        "network": {
            "bytes_sent": net.bytes_sent,
            "bytes_recv": net.bytes_recv,
            "sent_gb": round(net.bytes_sent / (1024**3), 2),
            "recv_gb": round(net.bytes_recv / (1024**3), 2)
        },
        "uptime": uptime_str,
        "boot_time": boot_time.isoformat(),
        "throttle": get_throttle_status()
    }

# =============================================================================
# PM2 / BOTS APIs
# =============================================================================

def get_pm2_list():
    """Liste tous les processus PM2"""
    try:
        result = subprocess.run([PM2_PATH, 'jlist'], capture_output=True, text=True)
        if result.returncode == 0:
            processes = json.loads(result.stdout)
            now = time.time() * 1000  # JS timestamp en ms
            return [{
                "id": p.get("pm_id"),
                "name": p.get("name"),
                "status": p.get("pm2_env", {}).get("status"),
                "cpu": p.get("monit", {}).get("cpu", 0),
                "memory": p.get("monit", {}).get("memory", 0),
                "memory_mb": round(p.get("monit", {}).get("memory", 0) / (1024**2), 1),
                "uptime": p.get("pm2_env", {}).get("pm_uptime"),
                "uptime_raw": int(now - p.get("pm2_env", {}).get("pm_uptime", now)) if p.get("pm2_env", {}).get("pm_uptime") else 0,
                "restarts": p.get("pm2_env", {}).get("restart_time", 0),
                "pid": p.get("pid"),
                "path": p.get("pm2_env", {}).get("pm_cwd")
            } for p in processes]
    except Exception as e:
        return {"error": str(e)}
    return []

def pm2_action(name, action):
    """Exécute une action PM2 (start, stop, restart)"""
    if action not in ['start', 'stop', 'restart']:
        return {"error": "Invalid action"}
    try:
        result = subprocess.run([PM2_PATH, action, name], capture_output=True, text=True)
        return {
            "success": result.returncode == 0,
            "stdout": result.stdout,
            "stderr": result.stderr
        }
    except Exception as e:
        return {"error": str(e)}

def pm2_restart_all():
    """Redémarre tous les processus PM2"""
    try:
        result = subprocess.run([PM2_PATH, 'restart', 'all'], capture_output=True, text=True)
        return {
            "success": result.returncode == 0,
            "stdout": result.stdout,
            "stderr": result.stderr
        }
    except Exception as e:
        return {"error": str(e)}

def pm2_flush_logs():
    """Vide tous les logs PM2"""
    try:
        result = subprocess.run([PM2_PATH, 'flush'], capture_output=True, text=True)
        return {
            "success": result.returncode == 0,
            "stdout": result.stdout,
            "stderr": result.stderr
        }
    except Exception as e:
        return {"error": str(e)}

def get_pm2_logs(name, lines=50):
    """Récupère les logs d'un processus PM2"""
    log_path = f"/home/Jaafar/.pm2/logs/{name}-out.log"
    error_path = f"/home/Jaafar/.pm2/logs/{name}-error.log"
    
    logs = {"out": [], "error": []}
    
    try:
        if os.path.exists(log_path):
            result = subprocess.run(['tail', '-n', str(lines), log_path], capture_output=True, text=True)
            logs["out"] = result.stdout.split('\n')
    except:
        pass
    
    try:
        if os.path.exists(error_path):
            result = subprocess.run(['tail', '-n', str(lines), error_path], capture_output=True, text=True)
            logs["error"] = result.stdout.split('\n')
    except:
        pass
    
    return logs

# =============================================================================
# ROUTES - Pages
# =============================================================================

@app.route('/')
def index():
    return render_template('index.html')

# =============================================================================
# ROUTES - API
# =============================================================================

@app.route('/api/system')
def api_system():
    return jsonify(get_system_stats())

@app.route('/api/system/info')
def api_system_info():
    """Retourne les infos système détaillées"""
    import platform
    info = {}
    
    # Pi Model
    try:
        with open('/proc/device-tree/model', 'r') as f:
            info['pi_model'] = f.read().strip().replace('\x00', '')
    except:
        info['pi_model'] = 'Unknown'
    
    # OS
    try:
        result = subprocess.run(['lsb_release', '-d', '-s'], capture_output=True, text=True)
        info['os'] = result.stdout.strip() if result.returncode == 0 else platform.system()
    except:
        info['os'] = platform.system()
    
    # Kernel
    info['kernel'] = platform.release()
    
    # Python
    info['python'] = platform.python_version()
    
    # Node.js
    try:
        result = subprocess.run(['node', '--version'], capture_output=True, text=True)
        info['node'] = result.stdout.strip() if result.returncode == 0 else 'N/A'
    except:
        info['node'] = 'N/A'
    
    # IP Locale
    try:
        import socket
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(("8.8.8.8", 80))
        info['ip_local'] = s.getsockname()[0]
        s.close()
    except:
        info['ip_local'] = 'N/A'
    
    # IP Tailscale
    try:
        result = subprocess.run(['tailscale', 'ip', '-4'], capture_output=True, text=True)
        info['ip_tailscale'] = result.stdout.strip() if result.returncode == 0 else 'N/A'
    except:
        info['ip_tailscale'] = 'N/A'
    
    return jsonify(info)

@app.route('/api/bots')
def api_bots():
    return jsonify(get_pm2_list())

@app.route('/api/bots/<name>/action', methods=['POST'])
def api_bot_action(name):
    action = request.json.get('action')
    return jsonify(pm2_action(name, action))

@app.route('/api/bots/<name>/logs')
def api_bot_logs(name):
    lines = request.args.get('lines', 50, type=int)
    return jsonify(get_pm2_logs(name, lines))

# Nouvelles routes pour l'historique
@app.route('/api/history')
def api_history():
    hours = request.args.get('hours', 24, type=int)
    return jsonify(get_metrics_history(hours))

@app.route('/api/bots/history')
def api_bots_history():
    hours = request.args.get('hours', 24, type=int)
    return jsonify(get_bot_history(hours))

@app.route('/api/alerts')
def api_alerts():
    limit = request.args.get('limit', 50, type=int)
    return jsonify(get_alerts(limit))

# Routes pour les notifications
@app.route('/api/notifications/webhook', methods=['GET', 'POST'])
def api_webhook():
    if request.method == 'GET':
        webhook = get_discord_webhook()
        return jsonify({"webhook": webhook[:20] + "..." if webhook else None, "configured": webhook is not None})
    else:
        webhook_url = request.json.get('webhook')
        if set_discord_webhook(webhook_url):
            return jsonify({"success": True})
        return jsonify({"success": False, "error": "Failed to save webhook"})

@app.route('/api/notifications/test', methods=['POST'])
def api_test_notification():
    success = send_discord_notification(
        "Test Notification",
        "Si tu vois ce message, les notifications fonctionnent !",
        65280  # Vert
    )
    return jsonify({"success": success})

# Routes pour les actions rapides
@app.route('/api/actions/restart-all', methods=['POST'])
def api_restart_all():
    return jsonify(pm2_restart_all())

@app.route('/api/actions/flush-logs', methods=['POST'])
def api_flush_logs():
    return jsonify(pm2_flush_logs())

@app.route('/api/actions/reboot', methods=['POST'])
def api_reboot():
    """Redémarre le Pi (nécessite sudo sans mot de passe pour reboot)"""
    try:
        # On schedule le reboot dans 5 secondes pour laisser le temps de répondre
        subprocess.Popen(['sudo', 'shutdown', '-r', '+0'], 
                        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        return jsonify({"success": True, "message": "Reboot initié"})
    except Exception as e:
        return jsonify({"success": False, "error": str(e)})

@app.route('/api/actions/speedtest', methods=['POST'])
def api_speedtest():
    """Lance un test de vitesse internet"""
    try:
        result = subprocess.run(
            ['speedtest', '--accept-license', '--accept-gdpr', '--format=json'],
            capture_output=True, text=True, timeout=120
        )
        if result.returncode == 0:
            data = json.loads(result.stdout)
            # Convertir bandwidth (bytes/s) en Mbps
            download_mbps = round(data['download']['bandwidth'] * 8 / 1_000_000, 1)
            upload_mbps = round(data['upload']['bandwidth'] * 8 / 1_000_000, 1)
            ping = round(data['ping']['latency'], 1)
            
            return jsonify({
                "success": True,
                "download": download_mbps,
                "upload": upload_mbps,
                "ping": ping,
                "isp": data.get('isp', 'Unknown'),
                "server": data.get('server', {}).get('name', 'Unknown'),
                "timestamp": datetime.now().strftime('%H:%M:%S')
            })
        else:
            return jsonify({"success": False, "error": result.stderr})
    except subprocess.TimeoutExpired:
        return jsonify({"success": False, "error": "Timeout (>2min)"})
    except Exception as e:
        return jsonify({"success": False, "error": str(e)})

# Ping Monitor
@app.route('/api/ping')
def api_ping():
    """Ping plusieurs hôtes et retourne les latences"""
    hosts = [
        ("Google", "8.8.8.8"),
        ("Cloudflare", "1.1.1.1"),
        ("Routeur", "192.168.129.1"),
    ]
    
    results = []
    for name, ip in hosts:
        try:
            result = subprocess.run(
                ['ping', '-c', '1', '-W', '2', ip],
                capture_output=True, text=True, timeout=5
            )
            if result.returncode == 0:
                # Extraire le temps du ping
                import re
                match = re.search(r'time[=<](\d+\.?\d*)', result.stdout)
                latency = float(match.group(1)) if match else None
                results.append({"name": name, "ip": ip, "latency": latency, "online": True})
            else:
                results.append({"name": name, "ip": ip, "latency": None, "online": False})
        except:
            results.append({"name": name, "ip": ip, "latency": None, "online": False})
    
    return jsonify(results)

# Stats globales
@app.route('/api/stats/global')
def api_stats_global():
    """Statistiques globales de tous les bots"""
    bots = get_pm2_list()
    
    total_memory = sum(b.get('memory_mb', 0) for b in bots)
    total_cpu = sum(b.get('cpu', 0) for b in bots)
    online_count = sum(1 for b in bots if b.get('status') == 'online')
    total_restarts = sum(b.get('restarts', 0) for b in bots)
    
    # Uptime le plus long
    longest_uptime = None
    longest_uptime_bot = None
    for bot in bots:
        uptime = bot.get('uptime_raw', 0)
        if uptime and (longest_uptime is None or uptime > longest_uptime):
            longest_uptime = uptime
            longest_uptime_bot = bot.get('name')
    
    return jsonify({
        "total_bots": len(bots),
        "online_bots": online_count,
        "total_memory_mb": round(total_memory, 1),
        "total_cpu_percent": round(total_cpu, 1),
        "total_restarts": total_restarts,
        "longest_uptime_bot": longest_uptime_bot,
        "longest_uptime": longest_uptime
    })

# =============================================================================
# qBittorrent API
# =============================================================================

QBITTORRENT_URL = "http://localhost:8080"
qbit_session = None

def get_qbit_session():
    """Obtient une session authentifiée qBittorrent"""
    global qbit_session
    import urllib.request
    import http.cookiejar
    
    if qbit_session is None:
        cj = http.cookiejar.CookieJar()
        qbit_session = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(cj))
    
    return qbit_session

def qbit_request(endpoint):
    """Requête à l'API qBittorrent"""
    try:
        opener = get_qbit_session()
        response = opener.open(f"{QBITTORRENT_URL}{endpoint}", timeout=5)
        return json.loads(response.read())
    except:
        return None

@app.route('/api/qbittorrent/stats')
def api_qbit_stats():
    """Stats globales qBittorrent"""
    try:
        # Transfer info
        transfer = qbit_request("/api/v2/transfer/info")
        # Torrents
        torrents = qbit_request("/api/v2/torrents/info")
        
        if transfer is None:
            return jsonify({"error": "qBittorrent non accessible", "online": False})
        
        # Calculs
        downloading = [t for t in torrents if t.get('state') in ['downloading', 'stalledDL', 'metaDL', 'forcedDL']]
        seeding = [t for t in torrents if t.get('state') in ['uploading', 'stalledUP', 'forcedUP']]
        
        return jsonify({
            "online": True,
            "dl_speed": transfer.get('dl_info_speed', 0),
            "ul_speed": transfer.get('up_info_speed', 0),
            "dl_speed_formatted": format_speed(transfer.get('dl_info_speed', 0)),
            "ul_speed_formatted": format_speed(transfer.get('up_info_speed', 0)),
            "total_downloaded": transfer.get('dl_info_data', 0),
            "total_uploaded": transfer.get('up_info_data', 0),
            "total_torrents": len(torrents) if torrents else 0,
            "downloading": len(downloading),
            "seeding": len(seeding),
            "paused": len([t for t in torrents if t.get('state') == 'pausedDL' or t.get('state') == 'pausedUP'])
        })
    except Exception as e:
        return jsonify({"error": str(e), "online": False})

@app.route('/api/qbittorrent/torrents')
def api_qbit_torrents():
    """Liste des torrents"""
    try:
        torrents = qbit_request("/api/v2/torrents/info")
        if torrents is None:
            return jsonify({"error": "qBittorrent non accessible", "torrents": []})
        
        return jsonify({
            "torrents": [{
                "name": t.get('name'),
                "size": t.get('size'),
                "size_formatted": format_size(t.get('size', 0)),
                "progress": round(t.get('progress', 0) * 100, 1),
                "state": t.get('state'),
                "dl_speed": t.get('dlspeed', 0),
                "ul_speed": t.get('upspeed', 0),
                "dl_speed_formatted": format_speed(t.get('dlspeed', 0)),
                "ul_speed_formatted": format_speed(t.get('upspeed', 0)),
                "eta": t.get('eta'),
                "ratio": round(t.get('ratio', 0), 2),
                "category": t.get('category', ''),
                "hash": t.get('hash')
            } for t in torrents[:50]]  # Limiter à 50
        })
    except Exception as e:
        return jsonify({"error": str(e), "torrents": []})

@app.route('/api/qbittorrent/action', methods=['POST'])
def api_qbit_action():
    """Actions sur les torrents (pause, resume, delete)"""
    try:
        action = request.json.get('action')
        torrent_hash = request.json.get('hash', 'all')
        
        opener = get_qbit_session()
        
        if action == 'pause':
            endpoint = f"/api/v2/torrents/pause?hashes={torrent_hash}"
        elif action == 'resume':
            endpoint = f"/api/v2/torrents/resume?hashes={torrent_hash}"
        elif action == 'delete':
            endpoint = f"/api/v2/torrents/delete?hashes={torrent_hash}&deleteFiles=false"
        else:
            return jsonify({"success": False, "error": "Action invalide"})
        
        opener.open(f"{QBITTORRENT_URL}{endpoint}", timeout=5)
        return jsonify({"success": True})
    except Exception as e:
        return jsonify({"success": False, "error": str(e)})

def format_speed(bytes_per_sec):
    """Formate une vitesse en unités lisibles"""
    if bytes_per_sec < 1024:
        return f"{bytes_per_sec} B/s"
    elif bytes_per_sec < 1024**2:
        return f"{bytes_per_sec/1024:.1f} KB/s"
    elif bytes_per_sec < 1024**3:
        return f"{bytes_per_sec/1024**2:.1f} MB/s"
    else:
        return f"{bytes_per_sec/1024**3:.2f} GB/s"

def format_size(bytes_size):
    """Formate une taille en unités lisibles"""
    if bytes_size < 1024:
        return f"{bytes_size} B"
    elif bytes_size < 1024**2:
        return f"{bytes_size/1024:.1f} KB"
    elif bytes_size < 1024**3:
        return f"{bytes_size/1024**2:.1f} MB"
    else:
        return f"{bytes_size/1024**3:.2f} GB"

# Network Sentinel
@app.route('/api/network-sentinel/status')
def api_sentinel_status():
    try:
        import urllib.request
        # Network Sentinel root endpoint returns status (no auth needed)
        with urllib.request.urlopen(f"{NETWORK_SENTINEL_URL}/", timeout=5) as response:
            data = json.loads(response.read())
            # Get device count from latest scan (needs auth)
            try:
                scan_data = sentinel_request("/api/scan/latest")
                data['devices_count'] = len(scan_data.get('devices', []))
            except:
                data['devices_count'] = 0
            return jsonify(data)
    except Exception as e:
        return jsonify({"error": str(e), "status": "offline"})

@app.route('/api/network-sentinel/devices')
def api_sentinel_devices():
    try:
        # Get devices from latest scan (needs auth)
        data = sentinel_request("/api/scan/latest")
        devices = data.get('devices', [])
        return jsonify({"devices": devices})
    except Exception as e:
        return jsonify({"error": str(e), "devices": []})

@app.route('/api/network-sentinel/alerts')
def api_sentinel_alerts():
    try:
        data = sentinel_request("/api/alerts?limit=10")
        return jsonify(data)
    except Exception as e:
        return jsonify({"error": str(e), "alerts": []})

# =============================================================================
# File Browser API
# =============================================================================

# Répertoires autorisés pour la navigation
ALLOWED_PATHS = [
    "/home/Jaafar",
    "/mnt/jaaf_hdd",
    "/var/log",
    "/tmp"
]

def is_path_allowed(path):
    """Vérifie si le chemin est dans les répertoires autorisés"""
    abs_path = os.path.abspath(path)
    for allowed in ALLOWED_PATHS:
        if abs_path.startswith(allowed):
            return True
    return False

@app.route('/api/files')
def api_files():
    """Liste les fichiers d'un répertoire"""
    path = request.args.get('path', '/home/Jaafar')
    
    # Sécurité: vérifier le chemin
    abs_path = os.path.abspath(path)
    if not is_path_allowed(abs_path):
        return jsonify({"error": "Accès non autorisé", "files": []})
    
    if not os.path.exists(abs_path):
        return jsonify({"error": "Chemin introuvable", "files": []})
    
    if not os.path.isdir(abs_path):
        return jsonify({"error": "Ce n'est pas un répertoire", "files": []})
    
    try:
        items = []
        for name in os.listdir(abs_path):
            item_path = os.path.join(abs_path, name)
            try:
                stat = os.stat(item_path)
                is_dir = os.path.isdir(item_path)
                items.append({
                    "name": name,
                    "path": item_path,
                    "is_dir": is_dir,
                    "size": stat.st_size if not is_dir else None,
                    "size_formatted": format_size(stat.st_size) if not is_dir else "--",
                    "modified": datetime.fromtimestamp(stat.st_mtime).strftime('%Y-%m-%d %H:%M'),
                    "permissions": oct(stat.st_mode)[-3:]
                })
            except (PermissionError, OSError):
                continue
        
        # Trier: dossiers d'abord, puis par nom
        items.sort(key=lambda x: (not x['is_dir'], x['name'].lower()))
        
        # Parent directory
        parent = os.path.dirname(abs_path)
        can_go_up = is_path_allowed(parent) and parent != abs_path
        
        return jsonify({
            "path": abs_path,
            "parent": parent if can_go_up else None,
            "files": items,
            "total": len(items)
        })
    except PermissionError:
        return jsonify({"error": "Permission refusée", "files": []})
    except Exception as e:
        return jsonify({"error": str(e), "files": []})

@app.route('/api/files/download')
def api_files_download():
    """Télécharge un fichier"""
    from flask import send_file
    
    path = request.args.get('path')
    if not path:
        return jsonify({"error": "Chemin requis"}), 400
    
    abs_path = os.path.abspath(path)
    if not is_path_allowed(abs_path):
        return jsonify({"error": "Accès non autorisé"}), 403
    
    if not os.path.exists(abs_path):
        return jsonify({"error": "Fichier introuvable"}), 404
    
    if os.path.isdir(abs_path):
        return jsonify({"error": "Impossible de télécharger un répertoire"}), 400
    
    try:
        return send_file(abs_path, as_attachment=True)
    except Exception as e:
        return jsonify({"error": str(e)}), 500

@app.route('/api/files/delete', methods=['POST'])
def api_files_delete():
    """Supprime un fichier ou dossier"""
    import shutil
    
    path = request.json.get('path')
    if not path:
        return jsonify({"success": False, "error": "Chemin requis"})
    
    abs_path = os.path.abspath(path)
    if not is_path_allowed(abs_path):
        return jsonify({"success": False, "error": "Accès non autorisé"})
    
    if not os.path.exists(abs_path):
        return jsonify({"success": False, "error": "Fichier introuvable"})
    
    try:
        if os.path.isdir(abs_path):
            shutil.rmtree(abs_path)
        else:
            os.remove(abs_path)
        return jsonify({"success": True})
    except Exception as e:
        return jsonify({"success": False, "error": str(e)})

@app.route('/api/files/preview')
def api_files_preview():
    """Prévisualise le contenu d'un fichier texte"""
    path = request.args.get('path')
    lines = request.args.get('lines', 100, type=int)
    
    if not path:
        return jsonify({"error": "Chemin requis"})
    
    abs_path = os.path.abspath(path)
    if not is_path_allowed(abs_path):
        return jsonify({"error": "Accès non autorisé"})
    
    if not os.path.exists(abs_path):
        return jsonify({"error": "Fichier introuvable"})
    
    if os.path.isdir(abs_path):
        return jsonify({"error": "Ce n'est pas un fichier"})
    
    # Limiter la taille
    max_size = 1024 * 1024  # 1 MB
    if os.path.getsize(abs_path) > max_size:
        return jsonify({"error": "Fichier trop volumineux (max 1 MB)"})
    
    try:
        with open(abs_path, 'r', errors='replace') as f:
            content = f.readlines()[:lines]
        return jsonify({
            "content": ''.join(content),
            "lines": len(content),
            "truncated": len(content) >= lines
        })
    except Exception as e:
        return jsonify({"error": f"Impossible de lire: {e}"})

# =============================================================================
# HEALTH MONITOR APIs - Watchdog, zram, swap, SMART, boots
# =============================================================================

def get_watchdog_status():
    """Récupère le status du watchdog"""
    result = {
        "active": False,
        "service_running": False,
        "device": None,
        "timeout": None,
        "last_boot_reason": None
    }
    
    try:
        # Check if watchdog service is running
        proc = subprocess.run(['systemctl', 'is-active', 'watchdog'], 
                            capture_output=True, text=True)
        result["service_running"] = proc.stdout.strip() == "active"
        
        # Check watchdog device
        if os.path.exists('/dev/watchdog'):
            result["device"] = "/dev/watchdog"
            result["active"] = True
        
        # Get timeout from config
        if os.path.exists('/etc/watchdog.conf'):
            with open('/etc/watchdog.conf', 'r') as f:
                for line in f:
                    if line.startswith('watchdog-timeout'):
                        result["timeout"] = int(line.split('=')[1].strip())
                        break
        
        # Check last reboot reason from journalctl
        proc = subprocess.run(
            ['journalctl', '-b', '-1', '-n', '50', '--no-pager', '-q'],
            capture_output=True, text=True, timeout=5
        )
        if 'watchdog' in proc.stdout.lower():
            result["last_boot_reason"] = "watchdog"
        
    except Exception as e:
        result["error"] = str(e)
    
    return result

def get_zram_status():
    """Récupère les stats de zram"""
    result = {
        "enabled": False,
        "devices": [],
        "total_size_mb": 0,
        "used_mb": 0,
        "compression_ratio": 0,
        "algorithm": None
    }
    
    try:
        # Check if zramswap service is running
        proc = subprocess.run(['systemctl', 'is-active', 'zramswap'], 
                            capture_output=True, text=True)
        result["enabled"] = proc.stdout.strip() == "active"
        
        # Get zram info using zramctl
        proc = subprocess.run(['zramctl', '--raw', '--noheadings', '-o', 
                              'NAME,ALGORITHM,DISKSIZE,DATA,COMPR,TOTAL,STREAMS'],
                             capture_output=True, text=True)
        
        if proc.returncode == 0 and proc.stdout.strip():
            for line in proc.stdout.strip().split('\n'):
                parts = line.split()
                if len(parts) >= 6:
                    device = {
                        "name": parts[0],
                        "algorithm": parts[1],
                        "disk_size": parts[2],
                        "data": parts[3],
                        "compressed": parts[4],
                        "total": parts[5]
                    }
                    result["devices"].append(device)
                    result["algorithm"] = parts[1]
                    
                    # Parse sizes
                    disk_size = parse_size(parts[2])
                    data_size = parse_size(parts[3])
                    compr_size = parse_size(parts[4])
                    
                    result["total_size_mb"] += disk_size / (1024*1024)
                    result["used_mb"] += data_size / (1024*1024)
                    
                    if compr_size > 0:
                        result["compression_ratio"] = round(data_size / compr_size, 2)
        
        result["total_size_mb"] = round(result["total_size_mb"], 1)
        result["used_mb"] = round(result["used_mb"], 1)
        
    except Exception as e:
        result["error"] = str(e)
    
    return result

def parse_size(size_str):
    """Parse size string like '4G', '512M', '100K', '3,9G' to bytes"""
    if not size_str or size_str == '0B':
        return 0
    
    try:
        size_str = size_str.strip().upper().replace(',', '.')
        multipliers = {'B': 1, 'K': 1024, 'M': 1024**2, 'G': 1024**3, 'T': 1024**4}
        
        for suffix, mult in multipliers.items():
            if size_str.endswith(suffix):
                return float(size_str[:-1]) * mult
        
        return float(size_str)
    except:
        return 0

def get_swap_details():
    """Récupère les détails complets du swap (fichier + zram)"""
    result = {
        "total_mb": 0,
        "used_mb": 0,
        "percent": 0,
        "sources": []
    }
    
    try:
        proc = subprocess.run(['swapon', '--show=NAME,TYPE,SIZE,USED,PRIO', '--noheadings', '--bytes'],
                             capture_output=True, text=True)
        
        if proc.returncode == 0 and proc.stdout.strip():
            for line in proc.stdout.strip().split('\n'):
                parts = line.split()
                if len(parts) >= 4:
                    name = parts[0]
                    swap_type = parts[1]
                    size = int(parts[2]) if parts[2].isdigit() else parse_size(parts[2])
                    used = int(parts[3]) if parts[3].isdigit() else parse_size(parts[3])
                    prio = int(parts[4]) if len(parts) > 4 and parts[4].lstrip('-').isdigit() else 0
                    
                    source = {
                        "name": name,
                        "type": swap_type,
                        "size_mb": round(size / (1024*1024), 1),
                        "used_mb": round(used / (1024*1024), 1),
                        "priority": prio
                    }
                    result["sources"].append(source)
                    result["total_mb"] += source["size_mb"]
                    result["used_mb"] += source["used_mb"]
        
        result["total_mb"] = round(result["total_mb"], 1)
        result["used_mb"] = round(result["used_mb"], 1)
        if result["total_mb"] > 0:
            result["percent"] = round(result["used_mb"] / result["total_mb"] * 100, 1)
        
    except Exception as e:
        result["error"] = str(e)
    
    return result

def get_disk_smart():
    """Récupère les données SMART du disque /dev/sda"""
    result = {
        "available": False,
        "device": "/dev/sda",
        "model": None,
        "health": None,
        "temperature": None,
        "power_on_hours": None,
        "errors": [],
        "attributes": []
    }
    
    try:
        if not os.path.exists('/dev/sda'):
            result["error"] = "Device /dev/sda not found"
            return result
        
        proc = subprocess.run(['sudo', 'smartctl', '-a', '/dev/sda', '-j'],
                             capture_output=True, text=True, timeout=30)
        
        if proc.stdout:
            data = json.loads(proc.stdout)
            result["available"] = True
            
            if 'model_name' in data:
                result["model"] = data['model_name']
            
            if 'smart_status' in data:
                result["health"] = "PASSED" if data['smart_status'].get('passed') else "FAILED"
            
            if 'temperature' in data:
                result["temperature"] = data['temperature'].get('current')
            
            if 'ata_smart_attributes' in data:
                for attr in data['ata_smart_attributes'].get('table', []):
                    attr_info = {
                        "id": attr.get('id'),
                        "name": attr.get('name'),
                        "value": attr.get('value'),
                        "worst": attr.get('worst'),
                        "raw": attr.get('raw', {}).get('value')
                    }
                    result["attributes"].append(attr_info)
                    
                    if attr.get('id') == 9:
                        result["power_on_hours"] = attr.get('raw', {}).get('value')
                    elif attr.get('id') == 199:
                        if attr.get('raw', {}).get('value', 0) > 0:
                            result["errors"].append({
                                "type": "CRC_Errors",
                                "count": attr.get('raw', {}).get('value')
                            })
            
            if 'ata_smart_error_log' in data:
                error_count = data['ata_smart_error_log'].get('summary', {}).get('count', 0)
                if error_count > 0:
                    result["errors"].append({
                        "type": "ATA_Errors",
                        "count": error_count
                    })
        else:
            result["error"] = proc.stderr or "Failed to read SMART data"
            
    except subprocess.TimeoutExpired:
        result["error"] = "Timeout reading SMART data"
    except json.JSONDecodeError:
        result["error"] = "Failed to parse SMART data"
    except Exception as e:
        result["error"] = str(e)
    
    return result

def get_boot_history():
    """Récupère l'historique des boots récents"""
    result = {
        "boots": [],
        "current_boot_id": None
    }
    
    try:
        proc = subprocess.run(['journalctl', '--list-boots', '--no-pager'],
                             capture_output=True, text=True, timeout=10)
        
        if proc.returncode == 0:
            lines = proc.stdout.strip().split('\n')
            for line in lines:
                if not line.strip():
                    continue
                parts = line.split()
                if len(parts) < 2:
                    continue
                    
                boot_idx = parts[0]
                if boot_idx == 'IDX' or not boot_idx.lstrip('-').isdigit():
                    continue
                    
                boot_id = parts[1]
                rest = ' '.join(parts[2:])
                dates = rest.split('—')
                
                boot_info = {
                    "index": int(boot_idx),
                    "id": boot_id,
                    "start": dates[0].strip() if dates else None,
                    "end": dates[1].strip() if len(dates) > 1 else "current"
                }
                
                if boot_idx == "0":
                    result["current_boot_id"] = boot_id
                    boot_info["current"] = True
                
                result["boots"].append(boot_info)
        
        proc = subprocess.run(['uptime', '-s'], capture_output=True, text=True)
        if proc.returncode == 0:
            result["boot_time"] = proc.stdout.strip()
            
    except Exception as e:
        result["error"] = str(e)
    
    return result

def get_services_status():
    """Récupère le status des services critiques"""
    services = ['watchdog', 'zramswap', 'pm2-Jaafar', 'jellyfin', 'qbittorrent-nox@Jaafar']
    result = []
    
    for service in services:
        service_info = {
            "name": service,
            "active": False,
            "status": "unknown"
        }
        
        try:
            proc = subprocess.run(['systemctl', 'is-active', service],
                                 capture_output=True, text=True, timeout=5)
            status = proc.stdout.strip()
            service_info["status"] = status
            service_info["active"] = status == "active"
        except:
            pass
        
        result.append(service_info)
    
    return result

def get_health_summary():
    """Récupère un résumé complet de la santé du système"""
    return {
        "timestamp": datetime.now().isoformat(),
        "watchdog": get_watchdog_status(),
        "zram": get_zram_status(),
        "swap": get_swap_details(),
        "services": get_services_status()
    }

# Health Monitor API Routes

@app.route('/api/health')
def api_health():
    """Résumé complet de la santé système"""
    return jsonify(get_health_summary())

@app.route('/api/health/watchdog')
def api_health_watchdog():
    """Status du watchdog"""
    return jsonify(get_watchdog_status())

@app.route('/api/health/zram')
def api_health_zram():
    """Stats zram"""
    return jsonify(get_zram_status())

@app.route('/api/health/swap')
def api_health_swap():
    """Détails swap"""
    return jsonify(get_swap_details())

@app.route('/api/health/disk-smart')
def api_health_disk_smart():
    """Données SMART du disque"""
    return jsonify(get_disk_smart())

@app.route('/api/health/boots')
def api_health_boots():
    """Historique des boots"""
    return jsonify(get_boot_history())

@app.route('/api/health/services')
def api_health_services():
    """Status des services critiques"""
    return jsonify(get_services_status())

# =============================================================================
# ROUTES - Server-Sent Events (temps réel)
# =============================================================================

@app.route('/api/stream')
def stream():
    """Stream SSE pour les mises à jour en temps réel"""
    def generate():
        while True:
            stats = get_system_stats()
            bots = get_pm2_list()
            
            # Sauvegarder les métriques toutes les 30 secondes
            if int(time.time()) % 30 == 0:
                save_metrics(stats)
            
            # Vérifier les alertes
            check_and_notify(stats, bots)
            
            data = {
                "system": stats,
                "bots": bots
            }
            yield f"data: {json.dumps(data)}\n\n"
            time.sleep(2)
    
    return Response(generate(), mimetype='text/event-stream')

# =============================================================================
# BACKGROUND TASKS
# =============================================================================

def background_metrics_collector():
    """Collecte les métriques en arrière-plan"""
    while True:
        try:
            stats = get_system_stats()
            bots = get_pm2_list()
            save_metrics(stats)
            save_bot_history(bots)
            check_and_notify(stats, bots)
        except Exception as e:
            print(f"Background collector error: {e}")
        time.sleep(30)  # Toutes les 30 secondes

def background_cleanup():
    """Nettoie les vieilles données"""
    while True:
        try:
            cleanup_old_metrics()
        except Exception as e:
            print(f"Cleanup error: {e}")
        time.sleep(86400)  # Une fois par jour

# =============================================================================
# MAIN
# =============================================================================

if __name__ == '__main__':
    # Initialiser la DB
    init_db()
    
    # Démarrer les tâches de fond
    collector_thread = threading.Thread(target=background_metrics_collector, daemon=True)
    collector_thread.start()
    
    cleanup_thread = threading.Thread(target=background_cleanup, daemon=True)
    cleanup_thread.start()
    
    # Démarrer le serveur
    app.run(host='0.0.0.0', port=5050, debug=False, threaded=True)
