const cpuHistory = [];
let startupItems = [];

function formatBytes(bytes) {
  if (!bytes || bytes <= 0) return '0 B';
  const units = ['B', 'KB', 'MB', 'GB', 'TB'];
  const i = Math.floor(Math.log(bytes) / Math.log(1024));
  return `${(bytes / Math.pow(1024, i)).toFixed(i >= 3 ? 1 : 0)} ${units[i]}`;
}

function formatUptime(seconds) {
  const d = Math.floor(seconds / 86400);
  const h = Math.floor((seconds % 86400) / 3600);
  const m = Math.floor((seconds % 3600) / 60);
  return d > 0 ? `${d}d ${h}h ${m}m` : `${h}h ${m}m`;
}

function showToast(msg) {
  const el = document.getElementById('toast');
  el.textContent = msg;
  el.classList.remove('hidden');
  clearTimeout(showToast._t);
  showToast._t = setTimeout(() => el.classList.add('hidden'), 3200);
}

function drawSparkline(values) {
  const canvas = document.getElementById('cpu-sparkline');
  if (!canvas) return;
  const ctx = canvas.getContext('2d');
  const w = canvas.width;
  const h = canvas.height;
  ctx.clearRect(0, 0, w, h);
  if (values.length < 2) return;

  ctx.strokeStyle = '#4f8cff';
  ctx.lineWidth = 2;
  ctx.beginPath();
  values.forEach((v, idx) => {
    const x = (idx / (values.length - 1)) * w;
    const y = h - (Math.min(100, Math.max(0, v)) / 100) * (h - 6) - 3;
    if (idx === 0) ctx.moveTo(x, y);
    else ctx.lineTo(x, y);
  });
  ctx.stroke();
}

function renderLauncherStrip(apps) {
  const strip = document.getElementById('launcher-strip');
  strip.innerHTML = '';
  for (const [key, info] of Object.entries(apps)) {
    const btn = document.createElement('button');
    btn.className = 'app-pill';
    btn.innerHTML = `<span class="pill-dot ${info.installed ? 'ok' : 'missing'}"></span>
      <span>${info.name}</span>
      <span class="muted">${info.installed ? 'Installed' : 'App Store'}</span>`;
    btn.onclick = () => launchApp(key);
    strip.appendChild(btn);
  }
  const bmBtn = document.getElementById('bm-launch-btn');
  if (apps.blackmagic && !apps.blackmagic.installed) {
    bmBtn.textContent = 'Get Blackmagic (App Store) ↗';
  } else {
    bmBtn.textContent = 'Open Blackmagic ↗';
  }
}

function renderSystem(sys, meta = {}) {
  const cloudNote =
    meta.mode === 'cloud-snapshot'
      ? ` · Cloud Snapshot (${meta.timestamp ? new Date(meta.timestamp).toLocaleString() : 'Waiting'})`
      : '';
  document.getElementById('host-meta').textContent =
    `${sys.model} · ${sys.chip} (${sys.cores} cores) · macOS ${sys.osVersion}${cloudNote}`;

  const totalCpu = Math.round((sys.cpu.user + sys.cpu.sys) * 10) / 10;
  cpuHistory.push(totalCpu);
  if (cpuHistory.length > 30) cpuHistory.shift();
  drawSparkline(cpuHistory);

  document.getElementById('cpu-total').textContent = `${totalCpu}%`;
  document.getElementById('cpu-breakdown').textContent =
    `User ${sys.cpu.user}% · Sys ${sys.cpu.sys}% · Idle ${sys.cpu.idle}%`;
  document.getElementById('cpu-bar').style.width = `${Math.min(100, totalCpu)}%`;

  const mem = sys.memory;
  document.getElementById('mem-used').textContent =
    `${formatBytes(mem.usedBytes)} / ${formatBytes(mem.totalBytes)}`;
  document.getElementById('mem-breakdown').textContent =
    `Active ${formatBytes(mem.activeBytes)} · Wired ${formatBytes(mem.wiredBytes)} · Compressed ${formatBytes(mem.compressedBytes)}`;
  document.getElementById('mem-bar').style.width = `${Math.min(100, mem.usedPercent)}%`;
  document.getElementById('mem-swap').textContent =
    `Swap: ${mem.swapUsed} used / ${mem.swapTotal} total`;

  document.getElementById('load-avg').textContent =
    sys.loadAvg.map((n) => n.toFixed(2)).join(' · ');
  document.getElementById('uptime-val').textContent = `Uptime: ${formatUptime(sys.uptimeSeconds)}`;

  const thermList = document.getElementById('thermal-list');
  thermList.innerHTML = sys.thermal.map((t) => `<li>• ${t}</li>`).join('');
}

function renderBattery(b) {
  const el = document.getElementById('battery-body');
  if (!b.present) {
    el.innerHTML = '<div class="muted">No internal battery detected (Desktop Mac).</div>';
    return;
  }
  el.innerHTML = `
    <div class="kv-item"><div class="k">Charge</div><div class="v">${b.chargePercent ?? '—'}% ${b.isCharging ? '⚡' : ''}</div></div>
    <div class="kv-item"><div class="k">Battery Health</div><div class="v">${b.healthPercent ?? '—'}%</div></div>
    <div class="kv-item"><div class="k">Cycle Count</div><div class="v">${b.cycleCount ?? '—'} / ${b.designCycleCount ?? 1000}</div></div>
    <div class="kv-item"><div class="k">Temperature</div><div class="v">${b.temperatureC ?? '—'} °C</div></div>
    <div class="kv-item"><div class="k">Capacity</div><div class="v">${b.nominalCapacityMah ?? '—'} / ${b.designCapacityMah ?? '—'} mAh</div></div>
    <div class="kv-item"><div class="k">Power Draw</div><div class="v">${b.watts ?? '—'} W (${b.voltageV ?? '—'}V)</div></div>
    <div class="kv-item"><div class="k">Source</div><div class="v">${b.powerSource ?? '—'}</div></div>
    <div class="kv-item"><div class="k">Adapter</div><div class="v">${b.adapterName ? `${b.adapterWatts}W` : 'Battery'}</div></div>
  `;
}

function renderDisk(d) {
  const el = document.getElementById('disk-body');
  const v = d.volume;
  const smartOk = String(d.smartStatus).toLowerCase() === 'verified';
  el.innerHTML = `
    <div class="kv-grid">
      <div class="kv-item"><div class="k">Drive</div><div class="v" style="font-size:13px">${d.deviceName}</div></div>
      <div class="kv-item"><div class="k">SMART Status</div><div class="v"><span class="badge ${smartOk ? 'badge-green' : 'badge-red'}">${d.smartStatus}</span></div></div>
      <div class="kv-item"><div class="k">Protocol / Type</div><div class="v" style="font-size:13px">${d.protocol} · ${d.solidState ? 'SSD' : 'HDD'}</div></div>
      <div class="kv-item"><div class="k">Available</div><div class="v">${formatBytes(v.availableBytes)}</div></div>
    </div>
    <div style="margin-top:12px">
      <div class="metric-sub">Volume Used: ${formatBytes(v.usedBytes)} / ${formatBytes(v.totalBytes)} (${v.usedPercent}%)</div>
      <div class="bar"><div class="bar-fill bar-amber" style="width:${Math.min(100, v.usedPercent)}%"></div></div>
    </div>
  `;
}

function renderStartupTable() {
  const q = document.getElementById('startup-search').value.trim().toLowerCase();
  const tbody = document.getElementById('startup-tbody');
  const filtered = startupItems.filter(
    (item) => item.label.toLowerCase().includes(q) || item.scope.toLowerCase().includes(q)
  );
  if (filtered.length === 0) {
    tbody.innerHTML = '<tr><td colspan="4" class="muted">No matching startup items.</td></tr>';
    return;
  }
  tbody.innerHTML = '';
  for (const item of filtered) {
    const tr = document.createElement('tr');
    const statusBadge = !item.enabled
      ? '<span class="badge badge-amber">Disabled</span>'
      : item.running
      ? `<span class="badge badge-green">Running (PID ${item.pid})</span>`
      : '<span class="badge badge-blue">Loaded</span>';

    tr.innerHTML = `
      <td><code>${item.label}</code></td>
      <td class="muted">${item.scope}</td>
      <td>${statusBadge}</td>
      <td style="display:flex; gap:6px;"></td>
    `;
    const actionsTd = tr.lastElementChild;

    const revealBtn = document.createElement('button');
    revealBtn.className = 'btn btn-ghost';
    revealBtn.textContent = 'Reveal';
    revealBtn.onclick = async () => {
      await fetch('/api/startup/reveal', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ itemPath: item.path }),
      });
      showToast(`Revealed ${item.file} in Finder`);
    };
    actionsTd.appendChild(revealBtn);

    if (item.editable) {
      const toggleBtn = document.createElement('button');
      toggleBtn.className = 'btn btn-secondary';
      toggleBtn.textContent = item.enabled ? 'Disable' : 'Enable';
      toggleBtn.onclick = async () => {
        const res = await fetch('/api/startup/toggle', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ itemPath: item.path }),
        });
        const data = await res.json();
        if (data.ok) {
          showToast(`${data.enabled ? 'Enabled' : 'Disabled'} ${item.label}`);
          await loadStartup();
        } else {
          showToast(data.error || 'Failed to toggle');
        }
      };
      actionsTd.appendChild(toggleBtn);
    }

    tbody.appendChild(tr);
  }
}

async function launchApp(appKey) {
  const res = await fetch('/api/launch', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ app: appKey }),
  });
  const data = await res.json();
  if (data.openedStore) {
    showToast('Opened Mac App Store for Blackmagic Disk Speed Test');
  } else if (data.ok) {
    showToast(`Launched ${data.launched}`);
  } else {
    showToast(data.error || 'Unable to launch app');
  }
}

async function loadOverview() {
  const res = await fetch('/api/overview');
  const data = await res.json();
  renderLauncherStrip(data.apps);
  renderSystem(data.system, { mode: data.mode, timestamp: data.timestamp });
  renderBattery(data.battery);
  renderDisk(data.disks);
  if (data.latestSpeedtest) {
    document.getElementById('speed-write').textContent = data.latestSpeedtest.writeMBs;
    document.getElementById('speed-read').textContent = data.latestSpeedtest.readMBs;
  }
}

async function loadStartup() {
  const res = await fetch('/api/startup');
  const data = await res.json();
  startupItems = data.items || [];
  renderStartupTable();
}

document.querySelectorAll('[data-launch]').forEach((btn) => {
  btn.addEventListener('click', () => launchApp(btn.getAttribute('data-launch')));
});

document.getElementById('refresh-btn').addEventListener('click', () => {
  loadOverview();
  loadStartup();
});

document.getElementById('startup-search').addEventListener('input', renderStartupTable);

document.getElementById('run-speedtest-btn').addEventListener('click', async (e) => {
  const btn = e.currentTarget;
  btn.disabled = true;
  btn.textContent = 'Running 256 MB uncached benchmark…';
  try {
    const res = await fetch('/api/speedtest', { method: 'POST' });
    const data = await res.json();
    if (data.error) {
      showToast(data.error);
    } else {
      document.getElementById('speed-write').textContent = data.writeMBs;
      document.getElementById('speed-read').textContent = data.readMBs;
      showToast(`Speed test complete: ${data.writeMBs} MB/s write, ${data.readMBs} MB/s read`);
    }
  } finally {
    btn.disabled = false;
    btn.textContent = 'Run Quick Disk Speed Test';
  }
});

setInterval(() => {
  if (document.getElementById('auto-refresh').checked) {
    loadOverview().catch(() => {});
  }
}, 3000);

loadOverview();
loadStartup();
