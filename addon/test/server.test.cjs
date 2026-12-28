const assert = require('node:assert/strict');
const { mkdtempSync, rmSync, writeFileSync } = require('node:fs');
const { tmpdir } = require('node:os');
const { join } = require('node:path');
const { PassThrough } = require('node:stream');
const test = require('node:test');
const { buildServer } = require('../dist/app');
const { loadOptions } = require('../dist/config');

const baseOptions = {
  username: 'user-secret',
  password: 'password-secret',
  api_token: 'token-secret',
  port: 8000,
  log_level: 'info',
};

function makeScraper(verifyCredentials = true, usages = [{ date: '2026-12-01', usage: 12 }]) {
  return async () => ({
    verifyCredentials: async () => verifyCredentials,
    fetchElectricityUsage: async () => usages,
  });
}

test('loadOptions rejects blank required credentials without printing option values', () => {
  const dir = mkdtempSync(join(tmpdir(), 'tokyo-gas-options-'));
  const file = join(dir, 'options.json');
  const stdout = [];
  const stderr = [];
  const oldWrite = process.stdout.write;
  const oldErrWrite = process.stderr.write;
  try {
    process.stdout.write = chunk => { stdout.push(String(chunk)); return true; };
    process.stderr.write = chunk => { stderr.push(String(chunk)); return true; };
    writeFileSync(file, JSON.stringify({ username: '  ', password: 'secret-pass' }));
    assert.throws(() => loadOptions(file), /Missing required option: username/);
    writeFileSync(file, JSON.stringify({ username: 'secret-user', password: '  ' }));
    assert.throws(() => loadOptions(file), /Missing required option: password/);
  } finally {
    process.stdout.write = oldWrite;
    process.stderr.write = oldErrWrite;
    rmSync(dir, { recursive: true, force: true });
  }
  assert.equal(stdout.join('') + stderr.join(''), '');
});

test('loadOptions sanitizes malformed options and constructs only validated fields', () => {
  const dir = mkdtempSync(join(tmpdir(), 'tokyo-gas-options-'));
  const file = join(dir, 'options.json');
  try {
    writeFileSync(file, '{"password":"parse-secret-sentinel"');
    assert.throws(() => loadOptions(file), error => {
      assert.equal(error.message, 'options.json is invalid JSON');
      assert.doesNotMatch(error.message, /parse-secret-sentinel/);
      return true;
    });
    writeFileSync(file, JSON.stringify({ username: 'user', password: 'pass', api_token: 7 }));
    assert.throws(() => loadOptions(file), { name: 'OptionsError', message: 'Invalid option: api_token' });
    writeFileSync(file, JSON.stringify({ username: 'user', password: 'pass', log_level: 'secret-level-sentinel' }));
    assert.throws(() => loadOptions(file), error => {
      assert.equal(error.name, 'OptionsError');
      assert.equal(error.message, 'Invalid option: log_level');
      assert.doesNotMatch(error.message, /secret-level-sentinel/);
      return true;
    });
    writeFileSync(file, JSON.stringify(['not', 'an', 'object']));
    assert.throws(() => loadOptions(file), { message: 'options.json must be a JSON object' });
    writeFileSync(file, JSON.stringify({
      username: ' user ', password: ' pass ', api_token: ' token ', ignored: 'extra',
    }));
    assert.deepEqual(loadOptions(file), {
      username: 'user', password: ' pass ', api_token: 'token', port: 8000, log_level: 'info',
    });
  } finally {
    rmSync(dir, { recursive: true, force: true });
  }
});

test('POST /login returns 204, 401, and sanitized 502 outcomes', async () => {
  const valid = buildServer(baseOptions, makeScraper(true));
  const invalid = buildServer(baseOptions, makeScraper(false));
  const failed = buildServer(baseOptions, async () => { throw new Error('password-secret https://secret.invalid'); });
  try {
    assert.equal((await valid.inject({ method: 'POST', url: '/login', headers: { authorization: 'Bearer token-secret' } })).statusCode, 204);
    assert.equal((await invalid.inject({ method: 'POST', url: '/login', headers: { authorization: 'Bearer token-secret' } })).statusCode, 401);
    const response = await failed.inject({ method: 'POST', url: '/login', headers: { authorization: 'Bearer token-secret' } });
    assert.equal(response.statusCode, 502);
    assert.deepEqual(response.json(), { error: 'scrape_failed' });
    assert.doesNotMatch(response.body, /password-secret|token-secret|secret\.invalid/);
  } finally {
    await Promise.all([valid.close(), invalid.close(), failed.close()]);
  }
});

test('GET /electricity-usages validates the date and returns mocked rows', async () => {
  const server = buildServer({ ...baseOptions, api_token: undefined }, makeScraper(true));
  try {
    const ok = await server.inject('/electricity-usages?date=2026-12-01');
    assert.equal(ok.statusCode, 200);
    assert.deepEqual(ok.json(), [{ date: '2026-12-01', usage: 12 }]);
    assert.equal((await server.inject('/electricity-usages')).statusCode, 400);
    const invalidDate = await server.inject('/electricity-usages?date=2026-02-30');
    assert.equal(invalidDate.statusCode, 400);
    assert.deepEqual(invalidDate.json(), { error: 'invalid_date' });
    assert.equal((await server.inject('/electricity-usages?date=2026-12-01&password=x')).statusCode, 400);
  } finally {
    await server.close();
  }
});

test('bearer auth rejects missing and wrong tokens and redacts sensitive log fields', async () => {
  const output = new PassThrough();
  const chunks = [];
  output.on('data', chunk => chunks.push(String(chunk)));
  const server = buildServer(baseOptions, makeScraper(), output);
  try {
    assert.equal((await server.inject({ method: 'POST', url: '/login' })).statusCode, 401);
    assert.equal((await server.inject('/electricity-usages')).statusCode, 401);
    assert.equal((await server.inject({ method: 'POST', url: '/login', headers: { authorization: 'Bearer wrong' } })).statusCode, 401);
    assert.equal((await server.inject({ method: 'POST', url: '/login', headers: { authorization: 'Bearer token-secret' } })).statusCode, 204);
    assert.equal((await server.inject({
      url: '/electricity-usages?date=2026-12-01&password=password-secret',
      headers: { authorization: 'Bearer token-secret' },
    })).statusCode, 400);
    server.log.info({
      username: baseOptions.username,
      password: baseOptions.password,
      api_token: baseOptions.api_token,
      req: { method: 'GET', url: '/test', headers: { authorization: `Bearer ${baseOptions.api_token}` } },
    }, 'redaction check');
    await new Promise(resolve => setImmediate(resolve));
    const logs = chunks.join('');
    assert.doesNotMatch(logs, /token-secret|password-secret|user-secret/);
    assert.match(logs, /\[REDACTED\]/);
  } finally {
    await server.close();
  }
});

test('GET /electricity-usages returns sanitized scraper errors', async () => {
  const server = buildServer({ ...baseOptions, api_token: undefined }, async () => { throw new Error('password-secret https://secret.invalid'); });
  try {
    const response = await server.inject('/electricity-usages?date=2026-12-01');
    assert.equal(response.statusCode, 502);
    assert.deepEqual(response.json(), { error: 'scrape_failed' });
    assert.doesNotMatch(response.body, /password-secret|token-secret|secret\.invalid/);
  } finally {
    await server.close();
  }
});
