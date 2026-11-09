const { test } = require('node:test');
const assert = require('node:assert/strict');
const { readFileSync, mkdtempSync, writeFileSync, rmSync } = require('node:fs');
const { tmpdir } = require('node:os');
const { join, resolve } = require('node:path');
const { createServer } = require('node:net');
const { parse } = require('yaml');

test('Compose isolates PostgreSQL and connects exactly two services', () => {
  const compose = parse(readFileSync(resolve(__dirname, '../../compose.yaml'), 'utf8'));
  const { portal, db } = compose.services;
  assert.deepEqual(Object.keys(compose.services).sort(), ['db', 'portal']);
  assert.equal(portal.environment.DB_HOST, 'db');
  assert.equal(portal.environment.DB_USER, 'portal_app');
  assert.equal(db.ports, undefined);
  assert.ok(portal.ports.every(port => port.startsWith('127.0.0.1:')));
  assert.ok(portal.networks.some(network => db.networks.includes(network)));
  assert.equal(portal.depends_on.db.condition, 'service_healthy');
  assert.deepEqual(portal.secrets, ['db_app_password']);
  assert.ok(db.volumes.includes('postgres_data:/var/lib/postgresql'));
  const init = readFileSync(resolve(__dirname, '../docker/postgres/10-init-portal.sh'), 'utf8');
  assert.ok(!init.includes('\r'), 'Linux init script must use LF line endings');
});

test('built application serves UI and stays live when database is unavailable', async t => {
  // Deliberately reject database connections; this checks failure handling,
  // not PostgreSQL compatibility or real inter-container connectivity.
  const rejectedDatabase = createServer(socket => socket.destroy());
  await new Promise(resolve => rejectedDatabase.listen(0, '127.0.0.1', resolve));
  t.after(() => new Promise(resolve => rejectedDatabase.close(resolve)));
  const directory = mkdtempSync(join(tmpdir(), 'b2b-infra-'));
  t.after(() => rmSync(directory, { recursive: true, force: true }));
  const passwordFile = join(directory, 'password');
  writeFileSync(passwordFile, 'test-secret-not-for-deployment');
  const originalEnvironment = { ...process.env };
  Object.assign(process.env, {
    DB_HOST: '127.0.0.1',
    DB_PORT: String(rejectedDatabase.address().port),
    DB_NAME: 'test', DB_USER: 'portal_app', DB_PASSWORD_FILE: passwordFile,
  });
  t.after(() => {
    for (const key of Object.keys(process.env)) {
      if (!(key in originalEnvironment)) delete process.env[key];
    }
    Object.assign(process.env, originalEnvironment);
  });
  const { createApplication } = await import('../dist/backend/main.js');
  const app = await createApplication();
  t.after(() => app.close());
  await app.listen(0, '127.0.0.1');
  const base = await app.getUrl();
  const page = await fetch(base);
  assert.equal(page.status, 200);
  assert.match(await page.text(), /<div id="root"><\/div>/);
  assert.match(page.headers.get('x-robots-tag'), /noindex/);
  for (let attempt = 0; attempt < 2; attempt++) {
    const readiness = await fetch(`${base}/api/health/ready`);
    assert.equal(readiness.status, 503);
    assert.equal(readiness.headers.get('cache-control'), 'no-store');
    const body = await readiness.text();
    assert.match(body, /unavailable/);
    assert.ok(!body.includes('test-secret'));
    assert.ok(!body.includes('127.0.0.1'));
    const live = await fetch(`${base}/api/health/live`);
    assert.equal(live.status, 200);
    assert.deepEqual(await live.json(), { status: 'ok' });
  }
  assert.equal((await fetch(`${base}/api/unknown`)).status, 404);
});
