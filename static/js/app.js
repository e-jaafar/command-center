/**
 * Command Center - Frontend Application v2.0
 * Real-time dashboard with history, notifications & quick actions
 */

// =============================================================================
// State
// =============================================================================

const state = {
    currentSection: 'system',
    bots: [],
    selectedBot: null,
    currentLogType: 'out',
    eventSource: null,
    connected: false,
    charts: {},
    confirmCallback: null
};

// =============================================================================
// DOM Elements
// =============================================================================

const $ = (sel) => document.querySelector(sel);
const $$ = (sel) => document.querySelectorAll(sel);

// =============================================================================
// Navigation
// =============================================================================

function initNavigation() {
    $$('.nav-btn').forEach(btn => {
        btn.addEventListener('click', () => {
            const section = btn.dataset.section;
            switchSection(section);
        });
    });
}

function switchSection(section) {
    $$('.nav-btn').forEach(btn => {
        btn.classList.toggle('active', btn.dataset.section === section);
    });
    
    $$('.section').forEach(sec => {
        sec.classList.toggle('active', sec.id === `section-${section}`);
    });
    
    state.currentSection = section;
    
    if (section === 'history') {
        loadHistory();
    } else if (section === 'actions') {
        loadWebhookStatus();
    } else if (section === 'network') {
        loadNetworkSentinel();
    } else if (section === 'qbit') {
        loadQBittorrent();
    } else if (section === 'files') {
        loadFiles();
    } else if (section === 'health') {
        loadHealthStatus();
    }
}

// =============================================================================
// System Stats
// =============================================================================

function updateSystemStats(data) {
    if (!data) return;
    
    // CPU
    $('#cpu-percent').textContent = `${Math.round(data.cpu.percent)}%`;
    $('#cpu-bar').style.width = `${data.cpu.percent}%`;
    updateProgressColor('#cpu-bar', data.cpu.percent);
    $('#cpu-temp').textContent = data.cpu.temperature ? `${data.cpu.temperature.toFixed(1)}°C` : '--°C';
    $('#cpu-freq').textContent = data.cpu.frequency ? `${Math.round(data.cpu.frequency)} MHz` : '-- MHz';
    
    // Memory
    $('#mem-percent').textContent = `${Math.round(data.memory.percent)}%`;
    $('#mem-bar').style.width = `${data.memory.percent}%`;
    updateProgressColor('#mem-bar', data.memory.percent);
    $('#mem-used').textContent = `${data.memory.used_gb} / ${data.memory.total_gb} GB`;
    
    // Swap
    $('#swap-percent').textContent = `${Math.round(data.swap.percent)}%`;
    $('#swap-bar').style.width = `${data.swap.percent}%`;
    updateProgressColor('#swap-bar', data.swap.percent, 70, 90);
    $('#swap-used').textContent = `${Math.round(data.swap.used_mb)} / ${Math.round(data.swap.total_mb)} MB`;
    
    // Disk
    $('#disk-percent').textContent = `${Math.round(data.disk.root.percent)}%`;
    $('#disk-bar').style.width = `${data.disk.root.percent}%`;
    updateProgressColor('#disk-bar', data.disk.root.percent);
    $('#disk-used').textContent = `${data.disk.root.used_gb} / ${data.disk.root.total_gb} GB`;
    
    // Info cards
    $('#uptime').textContent = data.uptime;
    
    if (data.disk.hdd) {
        $('#hdd-used').textContent = `${data.disk.hdd.used_tb} / ${data.disk.hdd.total_tb} TB`;
    }
    
    updateAlerts(data);
    updateThrottleStatus(data.throttle);
    
    $('#last-update').textContent = new Date().toLocaleTimeString('fr-FR');
}

function updateProgressColor(selector, value, warnThreshold = 70, critThreshold = 90) {
    const el = $(selector);
    el.classList.remove('warning', 'critical');
    if (value >= critThreshold) {
        el.classList.add('critical');
    } else if (value >= warnThreshold) {
        el.classList.add('warning');
    }
}

function updateAlerts(data) {
    const container = $('#alerts-container');
    const alerts = [];
    
    if (data.swap.percent > 90) {
        alerts.push({ type: 'critical', message: `Swap critique: ${Math.round(data.swap.percent)}% utilisé` });
    } else if (data.swap.percent > 70) {
        alerts.push({ type: 'warning', message: `Swap élevé: ${Math.round(data.swap.percent)}% utilisé` });
    }
    
    if (data.cpu.temperature > 80) {
        alerts.push({ type: 'critical', message: `Température CPU critique: ${data.cpu.temperature.toFixed(1)}°C` });
    } else if (data.cpu.temperature > 70) {
        alerts.push({ type: 'warning', message: `Température CPU élevée: ${data.cpu.temperature.toFixed(1)}°C` });
    }
    
    if (data.disk.root.percent > 90) {
        alerts.push({ type: 'critical', message: `Disque SD presque plein: ${data.disk.root.percent}%` });
    }
    
    container.innerHTML = alerts.map(alert => `
        <div class="alert ${alert.type}">
            <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
                <path d="M10.29 3.86L1.82 18a2 2 0 0 0 1.71 3h16.94a2 2 0 0 0 1.71-3L13.71 3.86a2 2 0 0 0-3.42 0z"></path>
                <line x1="12" y1="9" x2="12" y2="13"></line>
                <line x1="12" y1="17" x2="12.01" y2="17"></line>
            </svg>
            <span>${alert.message}</span>
        </div>
    `).join('');
}

function updateThrottleStatus(throttle) {
    const card = $('#throttle-card');
    const container = $('#throttle-items');
    
    if (!throttle) {
        card.style.display = 'none';
        return;
    }
    
    const issues = [];
    
    if (throttle.under_voltage_now) issues.push({ text: 'Sous-tension actuelle', active: true });
    if (throttle.throttled_now) issues.push({ text: 'Throttling actif', active: true });
    if (throttle.freq_capped_now) issues.push({ text: 'Fréquence limitée', active: true });
    if (throttle.under_voltage_occurred) issues.push({ text: 'Sous-tension passée', past: true });
    if (throttle.throttled_occurred) issues.push({ text: 'Throttling passé', past: true });
    if (throttle.freq_capped_occurred) issues.push({ text: 'Fréquence limitée passée', past: true });
    
    if (issues.length === 0) {
        card.style.display = 'none';
        return;
    }
    
    card.style.display = 'block';
    container.innerHTML = issues.map(issue => `
        <span class="throttle-item ${issue.active ? 'active' : ''} ${issue.past ? 'past' : ''}">${issue.text}</span>
    `).join('');
}

// =============================================================================
// History & Charts
// =============================================================================

async function loadHistory() {
    const hours = parseInt($('#history-range').value) || 24;
    
    try {
        const [historyRes, alertsRes] = await Promise.all([
            fetch(`/api/history?hours=${hours}`),
            fetch('/api/alerts?limit=20')
        ]);
        
        const history = await historyRes.json();
        const alerts = await alertsRes.json();
        
        updateCharts(history);
        updateAlertsHistory(alerts);
    } catch (err) {
        console.error('Error loading history:', err);
    }
}

function updateCharts(data) {
    if (!data || data.length === 0) {
        return;
    }
    
    const labels = data.map(d => {
        const date = new Date(d.timestamp);
        return date.toLocaleTimeString('fr-FR', { hour: '2-digit', minute: '2-digit' });
    });
    
    // Reduce data points for better performance
    const step = Math.max(1, Math.floor(data.length / 100));
    const filteredData = data.filter((_, i) => i % step === 0);
    const filteredLabels = labels.filter((_, i) => i % step === 0);
    
    // Chart options
    const commonOptions = {
        responsive: true,
        maintainAspectRatio: false,
        interaction: {
            intersect: false,
            mode: 'index'
        },
        plugins: {
            legend: {
                labels: { color: '#94a3b8' }
            }
        },
        scales: {
            x: {
                ticks: { color: '#64748b', maxTicksLimit: 8 },
                grid: { color: '#334155' }
            },
            y: {
                ticks: { color: '#64748b' },
                grid: { color: '#334155' },
                min: 0
            }
        }
    };
    
    // CPU & Temperature Chart
    if (state.charts.cpu) state.charts.cpu.destroy();
    state.charts.cpu = new Chart($('#chart-cpu'), {
        type: 'line',
        data: {
            labels: filteredLabels,
            datasets: [
                {
                    label: 'CPU %',
                    data: filteredData.map(d => d.cpu),
                    borderColor: '#3b82f6',
                    backgroundColor: 'rgba(59, 130, 246, 0.1)',
                    fill: true,
                    tension: 0.3
                },
                {
                    label: 'Température °C',
                    data: filteredData.map(d => d.temperature),
                    borderColor: '#ef4444',
                    backgroundColor: 'rgba(239, 68, 68, 0.1)',
                    fill: true,
                    tension: 0.3,
                    yAxisID: 'y1'
                }
            ]
        },
        options: {
            ...commonOptions,
            scales: {
                ...commonOptions.scales,
                y: { ...commonOptions.scales.y, max: 100 },
                y1: {
                    position: 'right',
                    ticks: { color: '#64748b' },
                    grid: { display: false },
                    min: 30,
                    max: 90
                }
            }
        }
    });
    
    // Memory & Swap Chart
    if (state.charts.memory) state.charts.memory.destroy();
    state.charts.memory = new Chart($('#chart-memory'), {
        type: 'line',
        data: {
            labels: filteredLabels,
            datasets: [
                {
                    label: 'RAM %',
                    data: filteredData.map(d => d.memory),
                    borderColor: '#22c55e',
                    backgroundColor: 'rgba(34, 197, 94, 0.1)',
                    fill: true,
                    tension: 0.3
                },
                {
                    label: 'Swap %',
                    data: filteredData.map(d => d.swap),
                    borderColor: '#f97316',
                    backgroundColor: 'rgba(249, 115, 22, 0.1)',
                    fill: true,
                    tension: 0.3
                }
            ]
        },
        options: { ...commonOptions, scales: { ...commonOptions.scales, y: { ...commonOptions.scales.y, max: 100 } } }
    });
    
    // Load Average Chart
    if (state.charts.load) state.charts.load.destroy();
    state.charts.load = new Chart($('#chart-load'), {
        type: 'line',
        data: {
            labels: filteredLabels,
            datasets: [
                {
                    label: 'Load Average',
                    data: filteredData.map(d => d.load),
                    borderColor: '#a855f7',
                    backgroundColor: 'rgba(168, 85, 247, 0.1)',
                    fill: true,
                    tension: 0.3
                }
            ]
        },
        options: commonOptions
    });
}

function updateAlertsHistory(alerts) {
    const container = $('#alerts-history-list');
    
    if (!alerts || alerts.length === 0) {
        container.innerHTML = '<div class="empty-state">Aucune alerte récente</div>';
        return;
    }
    
    container.innerHTML = alerts.map(alert => {
        const date = new Date(alert.timestamp);
        const timeStr = date.toLocaleString('fr-FR', { 
            day: '2-digit', month: '2-digit', 
            hour: '2-digit', minute: '2-digit' 
        });
        return `
            <div class="alert-item ${alert.severity}">
                <div class="alert-time">${timeStr}</div>
                <div class="alert-message">${alert.message}</div>
            </div>
        `;
    }).join('');
}

// =============================================================================
// Bots
// =============================================================================

function updateBots(bots) {
    if (!Array.isArray(bots)) return;
    
    state.bots = bots;
    const grid = $('#bots-grid');
    const select = $('#log-select');
    
    grid.innerHTML = bots.map(bot => {
        // Calculate uptime
        let uptimeStr = '--';
        if (bot.uptime) {
            const uptime = Date.now() - bot.uptime;
            const hours = Math.floor(uptime / 3600000);
            const mins = Math.floor((uptime % 3600000) / 60000);
            if (hours >= 24) {
                uptimeStr = `${Math.floor(hours/24)}j ${hours%24}h`;
            } else {
                uptimeStr = `${hours}h ${mins}m`;
            }
        }
        
        return `
            <div class="bot-card" data-bot="${bot.name}">
                <div class="bot-header">
                    <span class="bot-name">${formatBotName(bot.name)}</span>
                    <span class="bot-status ${bot.status}">${bot.status}</span>
                </div>
                <div class="bot-stats">
                    <div class="bot-stat">
                        <span class="label">CPU</span>
                        <span class="value">${bot.cpu}%</span>
                    </div>
                    <div class="bot-stat">
                        <span class="label">Mémoire</span>
                        <span class="value">${bot.memory_mb} MB</span>
                    </div>
                    <div class="bot-stat">
                        <span class="label">Uptime</span>
                        <span class="value">${uptimeStr}</span>
                    </div>
                    <div class="bot-stat">
                        <span class="label">Restarts</span>
                        <span class="value ${bot.restarts > 10 ? 'warning' : ''}">${bot.restarts}</span>
                    </div>
                </div>
            </div>
        `;
    }).join('');
    
    select.innerHTML = `
        <option value="">Sélectionner un bot...</option>
        ${bots.map(bot => `<option value="${bot.name}">${formatBotName(bot.name)}</option>`).join('')}
    `;
    
    $$('.bot-card').forEach(card => {
        card.addEventListener('click', () => openBotModal(card.dataset.bot));
    });
}

function formatBotName(name) {
    return name.replace(/-/g, ' ').replace(/\b\w/g, c => c.toUpperCase());
}

function openBotModal(botName) {
    const bot = state.bots.find(b => b.name === botName);
    if (!bot) return;
    
    state.selectedBot = botName;
    
    $('#modal-bot-name').textContent = formatBotName(botName);
    $('#modal-status').textContent = bot.status;
    $('#modal-status').className = `value ${bot.status}`;
    $('#modal-cpu').textContent = `${bot.cpu}%`;
    $('#modal-mem').textContent = `${bot.memory_mb} MB`;
    $('#modal-restarts').textContent = bot.restarts;
    
    $('#bot-modal').classList.add('active');
}

function closeBotModal() {
    $('#bot-modal').classList.remove('active');
    state.selectedBot = null;
}

async function botAction(action) {
    if (!state.selectedBot) return;
    
    try {
        const response = await fetch(`/api/bots/${state.selectedBot}/action`, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ action })
        });
        
        const result = await response.json();
        
        if (result.success) {
            showToast(`${action} effectué sur ${state.selectedBot}`, 'success');
            setTimeout(() => fetchData(), 1000);
            closeBotModal();
        } else {
            showToast(`Erreur: ${result.stderr || result.error}`, 'error');
        }
    } catch (err) {
        showToast(`Erreur: ${err.message}`, 'error');
    }
}

// =============================================================================
// Quick Actions
// =============================================================================

function initActions() {
    // Restart all bots
    $('#action-restart-all').addEventListener('click', () => {
        showConfirm('Restart All Bots', 'Redémarrer tous les bots PM2 ?', async () => {
            try {
                const res = await fetch('/api/actions/restart-all', { method: 'POST' });
                const result = await res.json();
                if (result.success) {
                    showToast('Tous les bots ont été redémarrés', 'success');
                } else {
                    showToast(`Erreur: ${result.error}`, 'error');
                }
            } catch (err) {
                showToast(`Erreur: ${err.message}`, 'error');
            }
        });
    });
    
    // Flush logs
    $('#action-flush-logs').addEventListener('click', () => {
        showConfirm('Vider les Logs', 'Supprimer tous les logs PM2 ?', async () => {
            try {
                const res = await fetch('/api/actions/flush-logs', { method: 'POST' });
                const result = await res.json();
                if (result.success) {
                    showToast('Logs vidés avec succès', 'success');
                } else {
                    showToast(`Erreur: ${result.error}`, 'error');
                }
            } catch (err) {
                showToast(`Erreur: ${err.message}`, 'error');
            }
        });
    });
    
    // Reboot Pi
    $('#action-reboot').addEventListener('click', () => {
        showConfirm('Reboot Pi', 'ATTENTION: Le Raspberry Pi va redémarrer. Continuer ?', async () => {
            try {
                const res = await fetch('/api/actions/reboot', { method: 'POST' });
                const result = await res.json();
                if (result.success) {
                    showToast('Reboot initié...', 'success');
                    setConnected(false);
                } else {
                    showToast(`Erreur: ${result.error}`, 'error');
                }
            } catch (err) {
                showToast(`Erreur: ${err.message}`, 'error');
            }
        });
    });
    
    // History range change
    $('#history-range').addEventListener('change', loadHistory);
}

// =============================================================================
// Settings
// =============================================================================

function initSettings() {
    // Open settings modal
    $('#settings-btn').addEventListener('click', openSettings);
    
    // Close settings modal
    $('#settings-close').addEventListener('click', closeSettings);
    $('#settings-modal').addEventListener('click', (e) => {
        if (e.target === $('#settings-modal')) closeSettings();
    });
    
    // Theme toggle
    $$('.theme-btn').forEach(btn => {
        btn.addEventListener('click', () => {
            const theme = btn.dataset.theme;
            setTheme(theme);
        });
    });
    
    // Load saved theme
    const savedTheme = localStorage.getItem('theme') || 'dark';
    setTheme(savedTheme);
    
    // Webhook config
    $('#save-webhook').addEventListener('click', async () => {
        const webhook = $('#webhook-input').value.trim();
        if (!webhook) {
            showToast('Entrez une URL de webhook', 'error');
            return;
        }
        
        try {
            const res = await fetch('/api/notifications/webhook', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({ webhook })
            });
            const result = await res.json();
            if (result.success) {
                showToast('Webhook sauvegardé', 'success');
                loadWebhookStatus();
            } else {
                showToast('Erreur de sauvegarde', 'error');
            }
        } catch (err) {
            showToast(`Erreur: ${err.message}`, 'error');
        }
    });
    
    $('#test-webhook').addEventListener('click', async () => {
        try {
            const res = await fetch('/api/notifications/test', { method: 'POST' });
            const result = await res.json();
            if (result.success) {
                showToast('Notification de test envoyée !', 'success');
            } else {
                showToast('Échec de l\'envoi', 'error');
            }
        } catch (err) {
            showToast(`Erreur: ${err.message}`, 'error');
        }
    });
}

function openSettings() {
    $('#settings-modal').classList.add('active');
    loadWebhookStatus();
    loadSystemInfo();
}

function closeSettings() {
    $('#settings-modal').classList.remove('active');
}

function setTheme(theme) {
    document.body.classList.toggle('light-theme', theme === 'light');
    localStorage.setItem('theme', theme);
    
    $$('.theme-btn').forEach(btn => {
        btn.classList.toggle('active', btn.dataset.theme === theme);
    });
}

async function loadSystemInfo() {
    try {
        const res = await fetch('/api/system/info');
        const info = await res.json();
        
        $('#info-pi-model').textContent = info.pi_model || '--';
        $('#info-os').textContent = info.os || '--';
        $('#info-kernel').textContent = info.kernel || '--';
        $('#info-python').textContent = info.python || '--';
        $('#info-node').textContent = info.node || '--';
        $('#info-ip-local').textContent = info.ip_local || '--';
        $('#info-ip-tailscale').textContent = info.ip_tailscale || '--';
    } catch (err) {
        console.error('Error loading system info:', err);
    }
}

async function loadWebhookStatus() {
    try {
        const res = await fetch('/api/notifications/webhook');
        const data = await res.json();
        
        const statusEl = $('#webhook-status');
        if (data.configured) {
            statusEl.innerHTML = `
                <span class="status-indicator online"></span>
                <span>Configuré (${data.webhook})</span>
            `;
        } else {
            statusEl.innerHTML = `
                <span class="status-indicator offline"></span>
                <span>Non configuré</span>
            `;
        }
    } catch (err) {
        console.error('Error loading webhook status:', err);
    }
}

// =============================================================================
// Logs
// =============================================================================

async function loadLogs() {
    const botName = $('#log-select').value;
    if (!botName) {
        $('#logs-content').textContent = 'Sélectionnez un bot pour voir les logs';
        return;
    }
    
    try {
        const response = await fetch(`/api/bots/${botName}/logs?lines=100`);
        const data = await response.json();
        
        const logs = state.currentLogType === 'out' ? data.out : data.error;
        $('#logs-content').textContent = logs.join('\n') || 'Aucun log disponible';
        
        const container = $('#logs-content');
        container.scrollTop = container.scrollHeight;
    } catch (err) {
        $('#logs-content').textContent = `Erreur: ${err.message}`;
    }
}

function initLogs() {
    $('#log-select').addEventListener('change', loadLogs);
    $('#refresh-logs').addEventListener('click', loadLogs);
    
    $$('.log-tab').forEach(tab => {
        tab.addEventListener('click', () => {
            $$('.log-tab').forEach(t => t.classList.remove('active'));
            tab.classList.add('active');
            state.currentLogType = tab.dataset.log;
            loadLogs();
        });
    });
}

// =============================================================================
// Network Sentinel
// =============================================================================

async function loadNetworkSentinel() {
    await Promise.all([
        loadSentinelStatus(),
        loadSentinelDevices(),
        loadSentinelAlerts()
    ]);
}

async function loadSentinelStatus() {
    try {
        const response = await fetch('/api/network-sentinel/status');
        const data = await response.json();
        
        const indicator = $('#sentinel-indicator');
        const statusText = $('#sentinel-status-text');
        
        if (data.error) {
            indicator.className = 'status-indicator offline';
            statusText.textContent = 'Network Sentinel hors ligne';
        } else {
            indicator.className = 'status-indicator online';
            statusText.textContent = `En ligne - ${data.devices_count || 0} appareils détectés`;
        }
    } catch (err) {
        $('#sentinel-indicator').className = 'status-indicator offline';
        $('#sentinel-status-text').textContent = 'Impossible de contacter Network Sentinel';
    }
}

async function loadSentinelDevices() {
    const grid = $('#devices-grid');
    
    try {
        const response = await fetch('/api/network-sentinel/devices');
        const data = await response.json();
        
        if (data.error) {
            grid.innerHTML = '<div class="no-data">Network Sentinel non disponible</div>';
            return;
        }
        
        const devices = data.devices || data || [];
        
        if (devices.length === 0) {
            grid.innerHTML = '<div class="no-data">Aucun appareil détecté</div>';
            return;
        }
        
        grid.innerHTML = devices.map(device => `
            <div class="device-card">
                <div class="device-icon ${device.online !== false ? 'online' : 'offline'}">
                    <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
                        ${getDeviceIcon(device.type || device.name)}
                    </svg>
                </div>
                <div class="device-info">
                    <div class="device-name">${device.name || device.hostname || 'Inconnu'}</div>
                    <div class="device-ip">${device.ip || device.ip_address || '--'}</div>
                    ${device.mac ? `<div class="device-mac">${device.mac}</div>` : ''}
                </div>
                <span class="device-status ${device.online === false ? 'offline' : ''}">${device.online === false ? 'Hors ligne' : 'En ligne'}</span>
            </div>
        `).join('');
    } catch (err) {
        grid.innerHTML = '<div class="no-data">Erreur de chargement</div>';
    }
}

function getDeviceIcon(type) {
    const t = (type || '').toLowerCase();
    
    if (t.includes('phone') || t.includes('iphone') || t.includes('android')) {
        return '<rect x="5" y="2" width="14" height="20" rx="2" ry="2"></rect><line x1="12" y1="18" x2="12.01" y2="18"></line>';
    }
    if (t.includes('laptop') || t.includes('mac') || t.includes('pc')) {
        return '<rect x="2" y="3" width="20" height="14" rx="2" ry="2"></rect><line x1="8" y1="21" x2="16" y2="21"></line><line x1="12" y1="17" x2="12" y2="21"></line>';
    }
    if (t.includes('pi') || t.includes('raspberry') || t.includes('server')) {
        return '<rect x="2" y="2" width="20" height="8" rx="2" ry="2"></rect><rect x="2" y="14" width="20" height="8" rx="2" ry="2"></rect><line x1="6" y1="6" x2="6.01" y2="6"></line><line x1="6" y1="18" x2="6.01" y2="18"></line>';
    }
    if (t.includes('tv') || t.includes('chromecast') || t.includes('shield')) {
        return '<rect x="2" y="7" width="20" height="15" rx="2" ry="2"></rect><polyline points="17 2 12 7 7 2"></polyline>';
    }
    // Default: generic device
    return '<rect x="4" y="4" width="16" height="16" rx="2" ry="2"></rect><circle cx="12" cy="12" r="2"></circle>';
}

async function loadSentinelAlerts() {
    const container = $('#sentinel-alerts');
    
    try {
        const response = await fetch('/api/network-sentinel/alerts');
        const data = await response.json();
        
        if (data.error) {
            container.innerHTML = '<div class="no-data">Network Sentinel non disponible</div>';
            return;
        }
        
        const alerts = data.alerts || data || [];
        
        if (alerts.length === 0) {
            container.innerHTML = '<div class="no-data">Aucune alerte récente</div>';
            return;
        }
        
        container.innerHTML = alerts.slice(0, 10).map(alert => `
            <div class="sentinel-alert ${alert.severity || 'info'}">
                <span class="alert-time">${formatAlertTime(alert.timestamp || alert.time)}</span>
                <span class="alert-message">${alert.message || alert.description}</span>
            </div>
        `).join('');
    } catch (err) {
        container.innerHTML = '<div class="no-data">Erreur de chargement</div>';
    }
}

function formatAlertTime(timestamp) {
    if (!timestamp) return '--:--';
    const date = new Date(timestamp);
    return date.toLocaleTimeString('fr-FR', { hour: '2-digit', minute: '2-digit' });
}

// =============================================================================
// Modals & UI
// =============================================================================

function initModal() {
    $('#modal-close').addEventListener('click', closeBotModal);
    $('#bot-modal').addEventListener('click', (e) => {
        if (e.target === $('#bot-modal')) closeBotModal();
    });
    
    $$('#bot-modal .modal-actions .btn').forEach(btn => {
        btn.addEventListener('click', () => botAction(btn.dataset.action));
    });
    
    // Confirm modal
    $('#confirm-close').addEventListener('click', closeConfirm);
    $('#confirm-cancel').addEventListener('click', closeConfirm);
    $('#confirm-modal').addEventListener('click', (e) => {
        if (e.target === $('#confirm-modal')) closeConfirm();
    });
    $('#confirm-ok').addEventListener('click', () => {
        if (state.confirmCallback) {
            state.confirmCallback();
        }
        closeConfirm();
    });
}

function showConfirm(title, message, callback) {
    $('#confirm-title').textContent = title;
    $('#confirm-message').textContent = message;
    state.confirmCallback = callback;
    $('#confirm-modal').classList.add('active');
}

function closeConfirm() {
    $('#confirm-modal').classList.remove('active');
    state.confirmCallback = null;
}

function showToast(message, type = 'info') {
    // Remove existing toasts
    $$('.toast').forEach(t => t.remove());
    
    const toast = document.createElement('div');
    toast.className = `toast toast-${type}`;
    toast.textContent = message;
    document.body.appendChild(toast);
    
    setTimeout(() => toast.classList.add('show'), 10);
    setTimeout(() => {
        toast.classList.remove('show');
        setTimeout(() => toast.remove(), 300);
    }, 3000);
}

// =============================================================================
// Data Fetching
// =============================================================================

async function fetchData() {
    try {
        const [systemRes, botsRes] = await Promise.all([
            fetch('/api/system'),
            fetch('/api/bots')
        ]);
        
        const systemData = await systemRes.json();
        const botsData = await botsRes.json();
        
        updateSystemStats(systemData);
        updateBots(botsData);
        
        setConnected(true);
    } catch (err) {
        console.error('Error fetching data:', err);
        setConnected(false);
    }
}

function startSSE() {
    if (state.eventSource) {
        state.eventSource.close();
    }
    
    state.eventSource = new EventSource('/api/stream');
    
    state.eventSource.onmessage = (event) => {
        try {
            const data = JSON.parse(event.data);
            updateSystemStats(data.system);
            updateBots(data.bots);
            setConnected(true);
        } catch (err) {
            console.error('SSE parse error:', err);
        }
    };
    
    state.eventSource.onerror = () => {
        setConnected(false);
        setTimeout(() => {
            if (!state.connected) {
                startSSE();
            }
        }, 5000);
    };
}

function setConnected(connected) {
    state.connected = connected;
    const badge = $('#connection-status');
    badge.classList.toggle('offline', !connected);
    badge.querySelector('span:last-child').textContent = connected ? 'Connecté' : 'Déconnecté';
}

// =============================================================================
// PWA
// =============================================================================

function initPWA() {
    if ('serviceWorker' in navigator) {
        navigator.serviceWorker.register('/static/sw.js')
            .then(reg => console.log('SW registered'))
            .catch(err => console.log('SW registration failed:', err));
    }
}

// =============================================================================
// Init
// =============================================================================

document.addEventListener('DOMContentLoaded', () => {
    initNavigation();
    initModal();
    initLogs();
    initActions();
    initSettings();
    initSpeedtest();
    initPWA();
    
    fetchData();
    startSSE();
    
    setInterval(() => {
        if (!state.connected) {
            fetchData();
        }
    }, 5000);
});

// =============================================================================
// Speedtest
// =============================================================================

function initSpeedtest() {
    const card = $('#speedtest-card');
    if (card) {
        card.addEventListener('click', runSpeedtest);
    }
}

async function runSpeedtest() {
    const card = $('#speedtest-card');
    const result = $('#speedtest-result');
    
    if (card.classList.contains('loading')) return;
    
    card.classList.add('loading');
    result.textContent = 'Test en cours...';
    
    try {
        const response = await fetch('/api/actions/speedtest', { method: 'POST' });
        const data = await response.json();
        
        if (data.success) {
            result.innerHTML = `↓${data.download} ↑${data.upload} <small>Mbps</small>`;
            showToast(`Ping: ${data.ping}ms | ${data.isp}`, 'success');
        } else {
            result.textContent = 'Erreur';
            showToast(data.error || 'Erreur speedtest', 'error');
        }
    } catch (err) {
        result.textContent = 'Erreur';
        showToast('Erreur de connexion', 'error');
    } finally {
        card.classList.remove('loading');
    }
}

// =============================================================================
// Ping Monitor
// =============================================================================

async function loadPing() {
    try {
        const response = await fetch('/api/ping');
        const data = await response.json();
        
        data.forEach(item => {
            let elementId = '';
            if (item.name === 'Google') elementId = 'ping-google';
            else if (item.name === 'Cloudflare') elementId = 'ping-cloudflare';
            else if (item.name === 'Routeur') elementId = 'ping-router';
            
            const el = $(`#${elementId}`);
            if (el) {
                if (item.online && item.latency !== null) {
                    el.textContent = `${item.latency.toFixed(1)} ms`;
                    el.className = 'ping-value ' + getPingClass(item.latency);
                } else {
                    el.textContent = 'Offline';
                    el.className = 'ping-value offline';
                }
            }
        });
    } catch (err) {
        console.error('Error loading ping:', err);
    }
}

function getPingClass(latency) {
    if (latency < 30) return 'good';
    if (latency < 100) return 'medium';
    return 'bad';
}

function initPing() {
    const refreshBtn = $('#refresh-ping');
    if (refreshBtn) {
        refreshBtn.addEventListener('click', loadPing);
    }
    // Load ping on page load
    loadPing();
    // Refresh every 30 seconds
    setInterval(loadPing, 30000);
}

// =============================================================================
// Global Stats
// =============================================================================

async function loadGlobalStats() {
    try {
        const response = await fetch('/api/stats/global');
        const data = await response.json();
        
        $('#global-bots-online').textContent = `${data.online_bots}/${data.total_bots}`;
        $('#global-memory').textContent = `${data.total_memory_mb} MB`;
        $('#global-cpu').textContent = `${data.total_cpu_percent}%`;
        $('#global-restarts').textContent = data.total_restarts;
    } catch (err) {
        console.error('Error loading global stats:', err);
    }
}

// =============================================================================
// qBittorrent
// =============================================================================

async function loadQBittorrent() {
    await Promise.all([
        loadQBitStats(),
        loadQBitTorrents()
    ]);
}

async function loadQBitStats() {
    try {
        const response = await fetch('/api/qbittorrent/stats');
        const data = await response.json();
        
        if (data.error || !data.online) {
            $('#qbit-dl-speed').textContent = 'Offline';
            $('#qbit-ul-speed').textContent = 'Offline';
            $('#qbit-count').textContent = '--';
            return;
        }
        
        $('#qbit-dl-speed').textContent = data.dl_speed_formatted;
        $('#qbit-ul-speed').textContent = data.ul_speed_formatted;
        $('#qbit-count').textContent = `${data.downloading}↓ ${data.seeding}↑`;
    } catch (err) {
        console.error('Error loading qBit stats:', err);
    }
}

async function loadQBitTorrents() {
    const container = $('#torrents-list');
    
    try {
        const response = await fetch('/api/qbittorrent/torrents');
        const data = await response.json();
        
        if (data.error) {
            container.innerHTML = '<div class="no-data">qBittorrent non accessible</div>';
            return;
        }
        
        const torrents = data.torrents || [];
        
        if (torrents.length === 0) {
            container.innerHTML = '<div class="no-data">Aucun torrent actif</div>';
            return;
        }
        
        container.innerHTML = torrents.slice(0, 20).map(t => `
            <div class="torrent-card" data-hash="${t.hash}">
                <div class="torrent-header">
                    <span class="torrent-name">${escapeHtml(t.name)}</span>
                    <span class="torrent-state ${t.state.toLowerCase()}">${formatTorrentState(t.state)}</span>
                </div>
                <div class="torrent-progress">
                    <div class="torrent-progress-bar">
                        <div class="torrent-progress-fill" style="width: ${t.progress}%"></div>
                    </div>
                    <div class="torrent-progress-text">
                        <span>${t.progress}%</span>
                        <span>${t.size_formatted}</span>
                    </div>
                </div>
                <div class="torrent-stats">
                    <span class="torrent-stat download">
                        <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
                            <polyline points="7 10 12 15 17 10"></polyline>
                            <line x1="12" y1="15" x2="12" y2="3"></line>
                        </svg>
                        ${t.dl_speed_formatted}
                    </span>
                    <span class="torrent-stat upload">
                        <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
                            <polyline points="17 8 12 3 7 8"></polyline>
                            <line x1="12" y1="3" x2="12" y2="15"></line>
                        </svg>
                        ${t.ul_speed_formatted}
                    </span>
                    <span class="torrent-stat">Ratio: ${t.ratio}</span>
                </div>
            </div>
        `).join('');
    } catch (err) {
        container.innerHTML = '<div class="no-data">Erreur de chargement</div>';
    }
}

function formatTorrentState(state) {
    const states = {
        'downloading': 'DL',
        'uploading': 'UL',
        'stalledDL': 'En attente',
        'stalledUP': 'Seed',
        'pausedDL': 'Pause',
        'pausedUP': 'Pause',
        'metaDL': 'Metadata',
        'forcedDL': 'Force DL',
        'forcedUP': 'Force UL',
        'error': 'Erreur'
    };
    return states[state] || state;
}

function escapeHtml(text) {
    const div = document.createElement('div');
    div.textContent = text;
    return div.innerHTML;
}

async function qbitAction(action, hash = 'all') {
    try {
        const response = await fetch('/api/qbittorrent/action', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ action, hash })
        });
        const result = await response.json();
        
        if (result.success) {
            showToast(`Action ${action} effectuée`, 'success');
            setTimeout(loadQBittorrent, 1000);
        } else {
            showToast(result.error || 'Erreur', 'error');
        }
    } catch (err) {
        showToast('Erreur de connexion', 'error');
    }
}

function initQBittorrent() {
    $('#qbit-pause-all')?.addEventListener('click', () => qbitAction('pause', 'all'));
    $('#qbit-resume-all')?.addEventListener('click', () => qbitAction('resume', 'all'));
    $('#qbit-refresh')?.addEventListener('click', loadQBittorrent);
}

// =============================================================================
// Health Monitor
// =============================================================================

async function loadHealthStatus() {
    await Promise.all([
        loadServicesStatus(),
        loadWatchdogStatus(),
        loadSwapStatus(),
        loadSmartStatus(),
        loadBootHistory()
    ]);
}

async function loadServicesStatus() {
    const container = $('#services-grid');
    
    try {
        const response = await fetch('/api/health/services');
        const services = await response.json();
        
        container.innerHTML = services.map(service => {
            const displayName = formatServiceName(service.name);
            const statusClass = service.active ? 'online' : 'offline';
            const statusText = service.active ? 'Actif' : 'Inactif';
            
            return `
                <div class="service-item ${statusClass}">
                    <span class="service-indicator"></span>
                    <span class="service-name">${displayName}</span>
                    <span class="service-status">${statusText}</span>
                </div>
            `;
        }).join('');
    } catch (err) {
        container.innerHTML = '<div class="no-data">Erreur de chargement</div>';
    }
}

function formatServiceName(name) {
    const names = {
        'watchdog': 'Watchdog',
        'zramswap': 'zram Swap',
        'pm2-Jaafar': 'PM2',
        'jellyfin': 'Jellyfin',
        'qbittorrent-nox@Jaafar': 'qBittorrent'
    };
    return names[name] || name;
}

async function loadWatchdogStatus() {
    try {
        const response = await fetch('/api/health/watchdog');
        const data = await response.json();
        
        const statusBadge = $('#watchdog-status');
        if (data.active && data.service_running) {
            statusBadge.textContent = 'Actif';
            statusBadge.className = 'status-badge online';
        } else if (data.active) {
            statusBadge.textContent = 'Device OK';
            statusBadge.className = 'status-badge warning';
        } else {
            statusBadge.textContent = 'Inactif';
            statusBadge.className = 'status-badge offline';
        }
        
        $('#watchdog-service').textContent = data.service_running ? 'En cours' : 'Arrêté';
        $('#watchdog-device').textContent = data.device || 'Non détecté';
        $('#watchdog-timeout').textContent = data.timeout ? `${data.timeout}s` : '--';
        
    } catch (err) {
        console.error('Error loading watchdog status:', err);
    }
}

async function loadSwapStatus() {
    try {
        const [swapRes, zramRes] = await Promise.all([
            fetch('/api/health/swap'),
            fetch('/api/health/zram')
        ]);
        
        const swap = await swapRes.json();
        const zram = await zramRes.json();
        
        $('#swap-total').textContent = `${swap.total_mb} MB`;
        $('#swap-usage').textContent = `${swap.used_mb} MB (${swap.percent}%)`;
        $('#zram-ratio').textContent = zram.compression_ratio ? `${zram.compression_ratio}x` : '--';
        
        const sourcesContainer = $('#swap-sources');
        if (swap.sources && swap.sources.length > 0) {
            sourcesContainer.innerHTML = swap.sources.map(source => {
                const percent = source.size_mb > 0 ? Math.round(source.used_mb / source.size_mb * 100) : 0;
                const typeIcon = source.type === 'zram' ? 'zram' : 'file';
                
                return `
                    <div class="swap-source">
                        <div class="swap-source-header">
                            <span class="swap-source-type ${typeIcon}">${source.type}</span>
                            <span class="swap-source-name">${source.name}</span>
                            <span class="swap-source-prio">Prio: ${source.priority}</span>
                        </div>
                        <div class="swap-source-bar">
                            <div class="swap-source-fill" style="width: ${percent}%"></div>
                        </div>
                        <div class="swap-source-stats">
                            <span>${source.used_mb} / ${source.size_mb} MB</span>
                            <span>${percent}%</span>
                        </div>
                    </div>
                `;
            }).join('');
        } else {
            sourcesContainer.innerHTML = '<div class="no-data">Aucun swap configuré</div>';
        }
        
    } catch (err) {
        console.error('Error loading swap status:', err);
    }
}

async function loadSmartStatus() {
    try {
        const response = await fetch('/api/health/disk-smart');
        const data = await response.json();
        
        const healthBadge = $('#smart-health');
        if (!data.available) {
            healthBadge.textContent = 'N/A';
            healthBadge.className = 'status-badge';
            $('#smart-model').textContent = data.error || 'Non disponible';
            return;
        }
        
        if (data.health === 'PASSED') {
            healthBadge.textContent = 'OK';
            healthBadge.className = 'status-badge online';
        } else {
            healthBadge.textContent = 'ATTENTION';
            healthBadge.className = 'status-badge offline';
        }
        
        $('#smart-model').textContent = data.model || '--';
        $('#smart-temp').textContent = data.temperature ? `${data.temperature}°C` : '--';
        $('#smart-hours').textContent = data.power_on_hours ? formatHours(data.power_on_hours) : '--';
        
        const errorsContainer = $('#smart-errors');
        if (data.errors && data.errors.length > 0) {
            errorsContainer.innerHTML = data.errors.map(error => `
                <div class="smart-error-item">
                    <span class="error-type">${error.type}</span>
                    <span class="error-count">${error.count}</span>
                </div>
            `).join('');
        } else {
            errorsContainer.innerHTML = '';
        }
        
    } catch (err) {
        console.error('Error loading SMART status:', err);
    }
}

function formatHours(hours) {
    if (hours > 8760) {
        const years = (hours / 8760).toFixed(1);
        return `${years} ans`;
    } else if (hours > 720) {
        const months = Math.round(hours / 720);
        return `${months} mois`;
    } else if (hours > 24) {
        const days = Math.round(hours / 24);
        return `${days} jours`;
    }
    return `${hours}h`;
}

async function loadBootHistory() {
    try {
        const response = await fetch('/api/health/boots');
        const data = await response.json();
        
        if (data.boot_time) {
            $('#current-boot-time').textContent = data.boot_time;
        }
        
        const container = $('#boots-list');
        if (data.boots && data.boots.length > 0) {
            container.innerHTML = data.boots.slice(0, 10).map(boot => {
                const isCurrent = boot.current;
                return `
                    <div class="boot-item ${isCurrent ? 'current' : ''}">
                        <span class="boot-index">${boot.index}</span>
                        <span class="boot-date">${boot.start || '--'}</span>
                        <span class="boot-end">${isCurrent ? 'En cours' : (boot.end || '--')}</span>
                    </div>
                `;
            }).join('');
        } else {
            container.innerHTML = '<div class="no-data">Aucun historique disponible</div>';
        }
        
    } catch (err) {
        console.error('Error loading boot history:', err);
    }
}

function initHealth() {
    $('#refresh-health')?.addEventListener('click', loadHealthStatus);
}

// =============================================================================
// File Browser
// =============================================================================

const filesState = {
    currentPath: '/home/Jaafar'
};

async function loadFiles(path) {
    if (path) {
        filesState.currentPath = path;
    }
    
    const container = $('#files-list');
    const pathDisplay = $('#current-path');
    
    pathDisplay.textContent = filesState.currentPath;
    container.innerHTML = '<div class="loading">Chargement...</div>';
    
    try {
        const response = await fetch(`/api/files?path=${encodeURIComponent(filesState.currentPath)}`);
        const data = await response.json();
        
        if (data.error) {
            container.innerHTML = `<div class="no-data">${data.error}</div>`;
            return;
        }
        
        const files = data.files || [];
        
        if (files.length === 0) {
            container.innerHTML = `
                <div class="files-empty">
                    <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
                        <path d="M22 19a2 2 0 0 1-2 2H4a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h5l2 3h9a2 2 0 0 1 2 2z"></path>
                    </svg>
                    <p>Dossier vide</p>
                </div>
            `;
            return;
        }
        
        container.innerHTML = files.map(file => `
            <div class="file-item" data-path="${escapeHtml(file.path)}" data-isdir="${file.is_dir}">
                <div class="file-icon ${getFileIconClass(file)}">
                    ${getFileIconSvg(file)}
                </div>
                <div class="file-info">
                    <div class="file-name">${escapeHtml(file.name)}</div>
                    <div class="file-meta">
                        <span>${file.size_formatted}</span>
                        <span>${file.modified}</span>
                    </div>
                </div>
                ${!file.is_dir ? `
                    <div class="file-actions">
                        <button class="file-action-btn download-btn" title="Télécharger">
                            <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
                                <path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4"></path>
                                <polyline points="7 10 12 15 17 10"></polyline>
                                <line x1="12" y1="15" x2="12" y2="3"></line>
                            </svg>
                        </button>
                    </div>
                ` : ''}
            </div>
        `).join('');
        
        // Add click handlers
        $$('.file-item').forEach(item => {
            item.addEventListener('click', (e) => {
                // Ignore if clicking on action buttons
                if (e.target.closest('.file-action-btn')) return;
                
                const path = item.dataset.path;
                const isDir = item.dataset.isdir === 'true';
                
                if (isDir) {
                    loadFiles(path);
                } else {
                    // Preview text files
                    previewFile(path);
                }
            });
        });
        
        // Download buttons
        $$('.download-btn').forEach(btn => {
            btn.addEventListener('click', (e) => {
                e.stopPropagation();
                const path = btn.closest('.file-item').dataset.path;
                window.open(`/api/files/download?path=${encodeURIComponent(path)}`, '_blank');
            });
        });
        
        // Update back button state
        const backBtn = $('#files-back');
        if (data.parent) {
            backBtn.disabled = false;
            backBtn.onclick = () => loadFiles(data.parent);
        } else {
            backBtn.disabled = true;
        }
        
    } catch (err) {
        container.innerHTML = '<div class="no-data">Erreur de connexion</div>';
    }
}

function getFileIconClass(file) {
    if (file.is_dir) return 'folder';
    
    const ext = file.name.split('.').pop().toLowerCase();
    const imageExts = ['jpg', 'jpeg', 'png', 'gif', 'webp', 'svg', 'ico'];
    const videoExts = ['mp4', 'mkv', 'avi', 'mov', 'webm'];
    const audioExts = ['mp3', 'wav', 'flac', 'ogg', 'm4a'];
    const codeExts = ['js', 'py', 'html', 'css', 'json', 'sh', 'ts', 'jsx', 'tsx'];
    const archiveExts = ['zip', 'tar', 'gz', 'rar', '7z'];
    
    if (imageExts.includes(ext)) return 'image';
    if (videoExts.includes(ext)) return 'video';
    if (audioExts.includes(ext)) return 'audio';
    if (codeExts.includes(ext)) return 'code';
    if (archiveExts.includes(ext)) return 'archive';
    
    return 'file';
}

function getFileIconSvg(file) {
    if (file.is_dir) {
        return `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
            <path d="M22 19a2 2 0 0 1-2 2H4a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h5l2 3h9a2 2 0 0 1 2 2z"></path>
        </svg>`;
    }
    return `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
        <path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z"></path>
        <polyline points="14 2 14 8 20 8"></polyline>
    </svg>`;
}

async function previewFile(path) {
    try {
        const response = await fetch(`/api/files/preview?path=${encodeURIComponent(path)}&lines=100`);
        const data = await response.json();
        
        if (data.error) {
            showToast(data.error, 'error');
            return;
        }
        
        // Show in a simple modal
        const filename = path.split('/').pop();
        showFilePreview(filename, data.content);
    } catch (err) {
        showToast('Impossible de prévisualiser', 'error');
    }
}

function showFilePreview(filename, content) {
    // Use the confirm modal structure for preview
    const modal = $('#confirm-modal');
    $('#confirm-title').textContent = filename;
    $('#confirm-message').innerHTML = `<pre class="file-preview-content">${escapeHtml(content)}</pre>`;
    $('#confirm-ok').style.display = 'none';
    $('#confirm-cancel').textContent = 'Fermer';
    modal.classList.add('active');
    
    // Reset when closed
    const resetModal = () => {
        $('#confirm-ok').style.display = '';
        $('#confirm-cancel').textContent = 'Annuler';
    };
    
    $('#confirm-cancel').addEventListener('click', resetModal, { once: true });
    $('#confirm-close').addEventListener('click', resetModal, { once: true });
}

function initFiles() {
    $('#files-back')?.addEventListener('click', () => {
        // Go to parent - handled in loadFiles
    });
    
    $('#files-refresh')?.addEventListener('click', () => loadFiles());
    
    // Shortcuts
    $$('.shortcut-btn').forEach(btn => {
        btn.addEventListener('click', () => {
            const path = btn.dataset.path;
            loadFiles(path);
            
            // Update active state
            $$('.shortcut-btn').forEach(b => b.classList.remove('active'));
            btn.classList.add('active');
        });
    });
}

// =============================================================================
// Init
// =============================================================================

document.addEventListener('DOMContentLoaded', () => {
    initNavigation();
    initModal();
    initLogs();
    initActions();
    initSettings();
    initSpeedtest();
    initPing();
    initQBittorrent();
    initFiles();
    initHealth();
    initPWA();
    
    fetchData();
    startSSE();
    loadGlobalStats();
    
    // Refresh global stats periodically
    setInterval(loadGlobalStats, 30000);
    
    setInterval(() => {
        if (!state.connected) {
            fetchData();
        }
    }, 5000);
});
