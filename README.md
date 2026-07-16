# Command Center

Cockpit opérationnel pour Raspberry Pi avec surveillance en temps réel, gestion des processus PM2 et diagnostic de santé système.

![Raspberry Pi](https://img.shields.io/badge/Raspberry%20Pi-5-c51a4a?logo=raspberrypi)
![Python](https://img.shields.io/badge/Python-3.11+-3776ab?logo=python)
![Flask](https://img.shields.io/badge/Flask-2.x-000000?logo=flask)

## Fonctionnalités

### Cockpit opérationnel v3
- **Score de santé** calculé en direct à partir du CPU, de la température, de la RAM, du swap, du disque, du throttling et des processus PM2
- **Priorité recommandée** qui transforme les métriques en prochaine action concrète
- **Palette de commandes** avec `Ctrl+K` ou `/` pour naviguer et agir sans chercher dans les menus
- **Navigation mémorisée** dans l’URL pour rouvrir ou partager directement une vue
- **Interface industrielle responsive** optimisée pour écran de contrôle, tablette et mobile

### Monitoring Système
- **CPU**: Utilisation, température, fréquence, load average
- **Mémoire**: RAM utilisée/disponible, pourcentage
- **Swap**: Utilisation avec détail des sources (fichier + zram)
- **Disque**: Espace SD card et HDD externe
- **Réseau**: Bytes envoyés/reçus, latence (ping)
- **Throttling**: Détection sous-tension et limitation fréquence

### Gestion des Bots (PM2)
- Liste des processus avec status, CPU, mémoire, uptime
- Actions: Start, Stop, Restart par bot
- Visualisation des logs (stdout/stderr)
- Restart all / Flush logs

### Health Monitor
- **Watchdog**: Status du watchdog hardware (BCM2835)
- **zram**: Compression ratio, algorithme, utilisation
- **Swap détaillé**: Répartition fichier/zram avec priorités
- **SMART Disk**: Santé HDD, température, heures d'utilisation, erreurs CRC
- **Boot History**: Historique des redémarrages via journalctl
- **Services**: État des services critiques (watchdog, zramswap, PM2, Jellyfin, qBittorrent)

### Intégrations
- **qBittorrent**: Vitesses DL/UL, liste des torrents, pause/resume
- **Network Sentinel**: Appareils sur le réseau, alertes
- **Explorateur de fichiers**: Navigation, téléchargement, prévisualisation

### Autres
- **Historique**: Graphiques CPU, mémoire, température sur 24h/7j
- **Notifications Discord**: Alertes via webhook (crash bot, température, etc.)
- **PWA**: Installation sur mobile comme app native
- **Thème**: Mode sombre/clair
- **Résilience**: pause du flux temps réel quand l’application est masquée, reprise automatique et mode PWA hors ligne

## Optimisations v3

- Un seul flux SSE par onglet, sans double initialisation ni notifications dupliquées
- Cache anti-concurrence pour éviter plusieurs collectes système/PM2 simultanées
- Mesure CPU plus rapide et rafraîchissements DOM réduits quand les processus n’ont pas changé
- Pings Google, Cloudflare et routeur exécutés en parallèle
- Requêtes historiques bornées pour protéger le Raspberry Pi contre les charges accidentelles
- SQLite en WAL avec temporisation pour les workers concurrents
- Validation stricte des chemins réels dans l’explorateur et protection des racines contre la suppression

## Installation

### Prérequis
- Raspberry Pi (testé sur Pi 5)
- Python 3.11+
- PM2 (pour la gestion des processus)

### Setup

```bash
# Cloner le repo
git clone https://github.com/e-jaafar/command-center.git
cd command-center

# Créer l'environnement virtuel
python3 -m venv venv
source venv/bin/activate

# Installer les dépendances
pip install -r requirements.txt

# Créer le dossier data
mkdir -p data

# Lancer avec PM2
pm2 start ecosystem.config.json

# Ou lancer directement
./start.sh
```

### Configuration sudoers (pour SMART)

Pour que le monitoring SMART fonctionne, ajouter dans `/etc/sudoers.d/`:
```
votre_user ALL=(ALL) NOPASSWD: /usr/sbin/smartctl
```

## API Endpoints

### Système
| Endpoint | Description |
|----------|-------------|
| `GET /api/system` | Stats système complètes |
| `GET /api/system/info` | Infos Pi (modèle, OS, IPs) |
| `GET /api/ping` | Latence réseau |
| `GET /api/history?hours=24` | Historique métriques |

### Bots
| Endpoint | Description |
|----------|-------------|
| `GET /api/bots` | Liste des processus PM2 |
| `POST /api/bots/<name>/action` | Action (start/stop/restart) |
| `GET /api/bots/<name>/logs` | Logs du bot |

### Health Monitor
| Endpoint | Description |
|----------|-------------|
| `GET /api/health` | Résumé santé système |
| `GET /api/health/watchdog` | Status watchdog |
| `GET /api/health/zram` | Stats zram |
| `GET /api/health/swap` | Détails swap |
| `GET /api/health/disk-smart` | Données SMART HDD |
| `GET /api/health/boots` | Historique boots |
| `GET /api/health/services` | État services |

### Actions
| Endpoint | Description |
|----------|-------------|
| `POST /api/actions/restart-all` | Restart tous les bots |
| `POST /api/actions/flush-logs` | Vider les logs PM2 |
| `POST /api/actions/reboot` | Reboot le Pi |
| `POST /api/actions/speedtest` | Test de vitesse internet |

## Structure

```
command-center/
├── app.py                 # Backend Flask
├── templates/
│   └── index.html         # Interface principale
├── static/
│   ├── css/style.css      # Styles
│   ├── js/app.js          # JavaScript frontend
│   ├── icons/             # Icônes PWA
│   ├── manifest.json      # PWA manifest
│   └── sw.js              # Service Worker
├── data/                  # Base de données (gitignore)
│   └── metrics.db
├── requirements.txt
├── ecosystem.config.json  # Config PM2
└── start.sh
```

## Configuration Système Recommandée

Pour un Pi stable avec ce dashboard:

### Swap + zram
```bash
# /etc/dphys-swapfile
CONF_SWAPSIZE=4096
CONF_MAXSWAP=8192

# /etc/default/zramswap
ALGO=zstd
PERCENT=50
PRIORITY=100
```

### Watchdog
```bash
# /etc/watchdog.conf
watchdog-device = /dev/watchdog
watchdog-timeout = 15
max-load-1 = 24
min-memory = 4096
max-temperature = 85000
```

## Accès

Par défaut, le dashboard est accessible sur le port **5050**:
- Local: `http://localhost:5050`
- Réseau: `http://<ip-du-pi>:5050`

Le port peut être changé avec `COMMAND_CENTER_PORT`. Les autres variables utiles sont :

| Variable | Valeur par défaut |
|----------|-------------------|
| `COMMAND_CENTER_PORT` | `5050` |
| `COMMAND_CENTER_DATA_DIR` | `<projet>/data` |
| `NETWORK_SENTINEL_URL` | `http://localhost:8000` |
| `QBITTORRENT_URL` | `http://localhost:8080` |
| `PM2_PATH` | `/usr/bin/pm2` |
| `BOOT_CONFIG_PATH` | `/boot/firmware/config.txt` |

## Tests

```bash
source venv/bin/activate
python -m unittest discover -s tests -v
node --check static/js/app.js
```

## License

MIT
