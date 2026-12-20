const OVERVIEW_KEY = 'latest:overview';
const STARTUP_KEY = 'latest:startup';
const SPEEDTEST_KEY = 'latest:speedtest';

function jsonResponse(data, status = 200) {
  return new Response(JSON.stringify(data), {
    status,
    headers: {
      'Content-Type': 'application/json; charset=utf-8',
      'Cache-Control': 'no-store',
    },
  });
}

async function verifyBearerToken(authHeader, expectedSecret) {
  if (!expectedSecret || !authHeader || !authHeader.startsWith('Bearer ')) {
    return false;
  }
  const provided = authHeader.slice('Bearer '.length).trim();
  const encoder = new TextEncoder();
  const [hashA, hashB] = await Promise.all([
    crypto.subtle.digest('SHA-256', encoder.encode(provided)),
    crypto.subtle.digest('SHA-256', encoder.encode(expectedSecret)),
  ]);
  return crypto.subtle.timingSafeEqual(hashA, hashB);
}

export default {
  async fetch(request, env) {
    const url = new URL(request.url);

    if (request.method === 'GET' && url.pathname === '/api/overview') {
      const [overviewRaw, speedRaw] = await Promise.all([
        env.SNAPSHOT_KV.get(OVERVIEW_KEY),
        env.SNAPSHOT_KV.get(SPEEDTEST_KEY),
      ]);
      if (!overviewRaw) {
        return jsonResponse({
          mode: 'cloud-snapshot',
          empty: true,
          timestamp: null,
          apps: {
            stats: { name: 'Stats', installed: false, path: null },
            'disk-drill': { name: 'Disk Drill', installed: false, path: null },
            coconutbattery: { name: 'coconutBattery', installed: false, path: null },
            blackmagic: { name: 'Blackmagic Disk Speed Test', installed: false, path: null },
            'startup-manager': { name: 'Startup Manager', installed: true, path: 'Mac Agent' },
          },
          system: {
            model: 'Waiting for Mac snapshot…',
            chip: 'Run mymachealth --push-url',
            cores: 0,
            osVersion: '—',
            uptimeSeconds: 0,
            loadAvg: [0, 0, 0],
            cpu: { user: 0, sys: 0, idle: 100 },
            memory: {
              totalBytes: 0,
              usedBytes: 0,
              activeBytes: 0,
              wiredBytes: 0,
              compressedBytes: 0,
              freeBytes: 0,
              usedPercent: 0,
              swapUsed: '0M',
              swapTotal: '0M',
            },
            thermal: ['No snapshot pushed yet.'],
          },
          battery: { present: false },
          disks: {
            deviceName: '—',
            protocol: '—',
            smartStatus: 'Pending',
            solidState: true,
            volume: { totalBytes: 0, usedBytes: 0, availableBytes: 0, usedPercent: 0 },
          },
        });
      }
      const overview = JSON.parse(overviewRaw);
      overview.mode = 'cloud-snapshot';
      if (speedRaw) {
        overview.latestSpeedtest = JSON.parse(speedRaw);
      }
      return jsonResponse(overview);
    }

    if (request.method === 'GET' && url.pathname === '/api/startup') {
      const startupRaw = await env.SNAPSHOT_KV.get(STARTUP_KEY);
      if (!startupRaw) {
        return jsonResponse({ items: [], mode: 'cloud-snapshot' });
      }
      const data = JSON.parse(startupRaw);
      data.mode = 'cloud-snapshot';
      data.items = (data.items || []).map((item) => ({ ...item, editable: false }));
      return jsonResponse(data);
    }

    if (request.method === 'POST' && url.pathname === '/api/snapshot') {
      const authorized = await verifyBearerToken(
        request.headers.get('Authorization'),
        env.INGEST_TOKEN
      );
      if (!authorized) {
        console.log(JSON.stringify({ event: 'snapshot_unauthorized' }));
        return jsonResponse({ error: 'Unauthorized' }, 401);
      }

      let payload;
      try {
        payload = await request.json();
      } catch {
        return jsonResponse({ error: 'Invalid JSON body' }, 400);
      }

      const writes = [];
      if (payload.overview) {
        writes.push(env.SNAPSHOT_KV.put(OVERVIEW_KEY, JSON.stringify(payload.overview)));
      }
      if (payload.startup) {
        writes.push(env.SNAPSHOT_KV.put(STARTUP_KEY, JSON.stringify(payload.startup)));
      }
      if (payload.speedtest) {
        writes.push(env.SNAPSHOT_KV.put(SPEEDTEST_KEY, JSON.stringify(payload.speedtest)));
      }
      await Promise.all(writes);

      console.log(
        JSON.stringify({
          event: 'snapshot_ingested',
          hasOverview: Boolean(payload.overview),
          hasStartup: Boolean(payload.startup),
          hasSpeedtest: Boolean(payload.speedtest),
        })
      );
      return jsonResponse({ ok: true, storedAt: new Date().toISOString() });
    }

    if (request.method === 'POST' && url.pathname === '/api/speedtest') {
      const speedRaw = await env.SNAPSHOT_KV.get(SPEEDTEST_KEY);
      if (speedRaw) {
        return jsonResponse(JSON.parse(speedRaw));
      }
      return jsonResponse(
        { error: 'Disk speed test runs on your local Mac. Push a snapshot with --include-speedtest.' },
        400
      );
    }

    if (
      request.method === 'POST' &&
      (url.pathname === '/api/launch' || url.pathname.startsWith('/api/startup/'))
    ) {
      return jsonResponse(
        { error: 'Local Mac actions are disabled in cloud read-only snapshot mode.' },
        400
      );
    }

    return env.ASSETS.fetch(request);
  },
};
