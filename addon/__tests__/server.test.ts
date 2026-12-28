import assert from 'node:assert/strict';
import { mkdtempSync, rmSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { PassThrough } from 'node:stream';
import { describe, it } from 'vitest';
import { buildServer } from '../src/app';
import { loadOptions } from '../src/config';
import { triggerAndWaitForResponse, withBrowser } from '../src/tokyo-gas-scraper';


describe('Tokyo Gas add-on', () => {
  const baseOptions = {
    username: 'user-secret',
    password: 'password-secret',
    api_token: 'token-secret',
    port: 8000,
    log_level: 'info',
  };

  function makeScraper(
    verifyCredentials = true,
    usages = [{ date: '2026-12-01', usage: 12 }],
    onRange?: (dates: string[]) => Promise<unknown[]>,
  ) {
    return async () => ({
      verifyCredentials: async () => verifyCredentials,
      fetchElectricityUsage: async () => usages,
      fetchElectricityUsageRange: async (dates: string[]) => (onRange ? onRange(dates) : usages),
    });
  }

  it('loadOptions rejects blank required credentials without printing option values', () => {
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
      assert.throws(() => loadOptions(file, {}), /Missing required option: username/);
      writeFileSync(file, JSON.stringify({ username: 'secret-user', password: '  ' }));
      assert.throws(() => loadOptions(file, {}), /Missing required option: password/);
    } finally {
      process.stdout.write = oldWrite;
      process.stderr.write = oldErrWrite;
      rmSync(dir, { recursive: true, force: true });
    }
    assert.equal(stdout.join('') + stderr.join(''), '');
  });

  it('loadOptions sanitizes malformed options and constructs only validated fields', () => {
    const dir = mkdtempSync(join(tmpdir(), 'tokyo-gas-options-'));
    const file = join(dir, 'options.json');
    try {
      writeFileSync(file, '{"password":"parse-secret-sentinel"');
      assert.throws(() => loadOptions(file), error => {
        assert.equal(error.name, 'OptionsError');
        assert.equal(error.message, 'options.json is invalid JSON');
        assert.doesNotMatch(error.message, /parse-secret-sentinel/);
        return true;
      });
      writeFileSync(file, JSON.stringify({ username: 'user', password: 'pass', api_token: 7 }));
      assert.throws(() => loadOptions(file, {}), { name: 'OptionsError', message: 'Invalid option: api_token' });
      writeFileSync(file, JSON.stringify({ username: 'user', password: 'pass', log_level: 'secret-level-sentinel' }));
      assert.throws(() => loadOptions(file, {}), error => {
        assert.equal(error.name, 'OptionsError');
        assert.equal(error.message, 'Invalid option: log_level');
        assert.doesNotMatch(error.message, /secret-level-sentinel/);
        return true;
      });
      writeFileSync(file, JSON.stringify(['not', 'an', 'object']));
      assert.throws(() => loadOptions(file, {}), { name: 'OptionsError', message: 'options.json must be a JSON object' });
      writeFileSync(file, JSON.stringify({
        username: ' user ', password: ' pass ', api_token: ' token ', ignored: 'extra',
      }));
      assert.deepEqual(loadOptions(file, {}), {
        username: 'user', password: ' pass ', api_token: 'token', port: 8000, log_level: 'info',
      });
    } finally {
      rmSync(dir, { recursive: true, force: true });
    }
  });

  it('loadOptions uses Docker environment values when options.json is absent', () => {
    const dir = mkdtempSync(join(tmpdir(), 'tokyo-gas-no-options-'));
    const file = join(dir, 'missing-options.json');
    try {
      assert.deepEqual(loadOptions(file, {
        TOKYO_GAS_USERNAME: ' env-user ',
        TOKYO_GAS_PASSWORD: ' env pass ',
        TOKYO_GAS_API_TOKEN: ' env-token ',
        PORT: '8123',
        LOG_LEVEL: 'debug',
      }), {
        username: 'env-user', password: ' env pass ', api_token: 'env-token', port: 8123, log_level: 'debug',
      });
    } finally {
      rmSync(dir, { recursive: true, force: true });
    }
  });

  it('environment values override blank add-on options', () => {
    const dir = mkdtempSync(join(tmpdir(), 'tokyo-gas-env-override-'));
    const file = join(dir, 'options.json');
    try {
      writeFileSync(file, JSON.stringify({ username: '', password: '', api_token: '', port: 8000, log_level: 'info' }));
      assert.deepEqual(loadOptions(file, {
        TOKYO_GAS_USERNAME: 'env-user',
        TOKYO_GAS_PASSWORD: 'env-password',
        TOKYO_GAS_API_TOKEN: 'env-token',
        PORT: '9000',
        LOG_LEVEL: 'warn',
      }), {
        username: 'env-user', password: 'env-password', api_token: 'env-token', port: 9000, log_level: 'warn',
      });
      writeFileSync(file, JSON.stringify({ username: 'file-user', password: 'file-pass', api_token: 'file-token' }));
      assert.equal(loadOptions(file, { TOKYO_GAS_API_TOKEN: '   ' }).api_token, 'file-token');
    } finally {
      rmSync(dir, { recursive: true, force: true });
    }
  });

  it('loadOptions rejects invalid environment settings without leaking values', () => {
    const dir = mkdtempSync(join(tmpdir(), 'tokyo-gas-invalid-env-'));
    const file = join(dir, 'missing-options.json');
    try {
      for (const PORT of ['80abc', '99999']) {
        assert.throws(() => loadOptions(file, {
          TOKYO_GAS_USERNAME: 'user', TOKYO_GAS_PASSWORD: 'password-secret', PORT,
        }), error => {
          assert.equal(error.name, 'OptionsError');
          assert.equal(error.message, 'Invalid option: port');
          assert.doesNotMatch(error.message, /password-secret|80abc|99999/);
          return true;
        });
      }
      assert.throws(() => loadOptions(file, {
        TOKYO_GAS_USERNAME: 'user',
        TOKYO_GAS_PASSWORD: 'password-secret',
        LOG_LEVEL: 'secret-log-level',
      }), error => {
        assert.equal(error.name, 'OptionsError');
        assert.equal(error.message, 'Invalid option: log_level');
        assert.doesNotMatch(error.message, /password-secret|secret-log-level/);
        return true;
      });
      assert.throws(() => loadOptions(file, {}), {
        name: 'OptionsError', message: 'Missing required option: username',
      });
    } finally {
      rmSync(dir, { recursive: true, force: true });
    }
  });

  it('POST /login returns 204, 401, and sanitized 502 outcomes', async () => {
    const valid = buildServer(baseOptions, makeScraper(true));
    const invalid = buildServer(baseOptions, makeScraper(false));
    const failed = buildServer(baseOptions, async () => { throw new Error('password-secret https://secret.invalid'); });
    try {
      assert.equal((await valid.inject({ method: 'POST', url: '/login', headers: { authorization: 'Bearer token-secret' } })).statusCode, 204);
      assert.equal((await valid.inject({
        method: 'POST',
        url: '/login',
        headers: { authorization: 'Bearer token-secret', 'content-type': 'application/json' },
        payload: '{}',
      })).statusCode, 204);
      assert.equal((await valid.inject({
        method: 'POST',
        url: '/login',
        headers: { authorization: 'Bearer token-secret', 'content-type': 'application/octet-stream' },
      })).statusCode, 204);
      assert.equal((await valid.inject({
        method: 'POST',
        url: '/login',
        headers: { 'content-type': 'application/octet-stream' },
      })).statusCode, 401);
      assert.equal((await valid.inject({
        method: 'POST',
        url: '/login',
        headers: { authorization: 'Bearer token-secret', 'content-type': 'application/octet-stream' },
        payload: Buffer.from('unexpected'),
      })).statusCode, 415);
      assert.equal((await invalid.inject({ method: 'POST', url: '/login', headers: { authorization: 'Bearer token-secret' } })).statusCode, 401);
      const response = await failed.inject({ method: 'POST', url: '/login', headers: { authorization: 'Bearer token-secret' } });
      assert.equal(response.statusCode, 502);
      assert.deepEqual(response.json(), { error: 'scrape_failed' });
      assert.doesNotMatch(response.body, /password-secret|token-secret|secret\.invalid/);
    } finally {
      await Promise.all([valid.close(), invalid.close(), failed.close()]);
    }
  });

  it('GET /electricity-usages validates the date and returns mocked rows', async () => {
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

  it('bearer auth rejects missing and wrong tokens and redacts sensitive log fields', async () => {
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

  it('GET /electricity-usages supports date ranges and validates range constraints', async () => {
    const receivedRanges: string[][] = [];
    const server = buildServer(
      { ...baseOptions, api_token: undefined },
      makeScraper(true, [{ date: '2026-12-01', usage: 12 }], async dates => {
        receivedRanges.push(dates);
        return dates.map((date, idx) => ({ date: `${date}T00:00:00+09:00`, usage: idx + 1 }));
      }),
    );
    try {
      const ok = await server.inject('/electricity-usages?start_date=2026-12-01&end_date=2026-12-03');
      assert.equal(ok.statusCode, 200);
      assert.deepEqual(receivedRanges, [['2026-12-01', '2026-12-02', '2026-12-03']]);
      assert.equal(ok.json().length, 3);

      const maxOk = await server.inject('/electricity-usages?start_date=2026-01-01&end_date=2026-03-31');
      assert.equal(maxOk.statusCode, 200);
      assert.equal(receivedRanges[1]?.length, 90);

      for (const query of [
        'date=2026-12-01&start_date=2026-12-01',
        'date=2026-12-01&start_date=2026-12-01&end_date=2026-12-02',
        'start_date=2026-12-01',
        'end_date=2026-12-03',
        'start_date=2026-02-30&end_date=2026-03-01',
        'start_date=2026-12-01&end_date=2026-02-30',
        'start_date=2026-12-03&end_date=2026-12-01',
        'start_date=2026-01-01&end_date=2026-04-01',
      ]) {
        assert.equal((await server.inject(`/electricity-usages?${query}`)).statusCode, 400, query);
      }

      const tooLarge = await server.inject('/electricity-usages?start_date=2026-01-01&end_date=2026-04-01');
      assert.deepEqual(tooLarge.json(), { error: 'date_range_too_large' });
      const reversed = await server.inject('/electricity-usages?start_date=2026-12-03&end_date=2026-12-01');
      assert.deepEqual(reversed.json(), { error: 'invalid_date_range' });
    } finally {
      await server.close();
    }
  });

  it('GET /electricity-usages returns sanitized scraper errors', async () => {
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

  it('scrape requests run sequentially and a failure does not wedge the queue', async () => {
    let concurrent = 0;
    let maxConcurrent = 0;
    let calls = 0;
    const server = buildServer({ ...baseOptions, api_token: undefined }, async () => ({
      verifyCredentials: async () => true,
      fetchElectricityUsage: async () => {
        calls += 1;
        const call = calls;
        concurrent += 1;
        maxConcurrent = Math.max(maxConcurrent, concurrent);
        await new Promise(resolve => setTimeout(resolve, 20));
        concurrent -= 1;
        if (call === 1) throw new Error('first scrape failed');
        return [{ date: '2026-12-01', usage: 12 }];
      },
      fetchElectricityUsageRange: async () => [{ date: '2026-12-01', usage: 12 }],
    }));
    try {
      const responses = await Promise.all([
        server.inject('/electricity-usages?date=2026-12-01'),
        server.inject('/electricity-usages?date=2026-12-02'),
      ]);
      assert.equal(maxConcurrent, 1);
      assert.deepEqual(responses.map(response => response.statusCode), [502, 200]);
      assert.equal(calls, 2);
    } finally {
      await server.close();
    }
  });

  it('browser closes after context or page setup failures and preserves the original error', async () => {
    const logs = [];
    const logger = {
      info: (...args) => logs.push(args),
      error: (...args) => logs.push(args),
    };
    for (const failure of ['newContext', 'newPage']) {
      let closeCalls = 0;
      const browser = {
        newContext: async () => {
          if (failure === 'newContext') throw new Error('context secret sentinel');
          return { newPage: async () => { throw new Error('page secret sentinel'); } };
        },
        close: async () => { closeCalls += 1; throw new Error('close secret sentinel'); },
      };
      await assert.rejects(
        withBrowser(logger, async () => 'unused', async () => browser),
        new RegExp(`${failure === 'newContext' ? 'context' : 'page'} secret sentinel`),
      );
      assert.equal(closeCalls, 1);
    }
    assert.doesNotMatch(JSON.stringify(logs), /page secret sentinel|close secret sentinel/);
    assert.doesNotMatch(JSON.stringify(logs), /context secret sentinel/);
    assert.match(JSON.stringify(logs), /Error/);
  });

  it('triggerAndWaitForResponse prevents unhandled rejection when click fails', async () => {
    const unhandled = [];
    const onUnhandled = reason => unhandled.push(reason);
    process.on('unhandledRejection', onUnhandled);
    try {
      let rejectWait;
      const responsePromise = new Promise((_resolve, reject) => { rejectWait = reject; });
      await assert.rejects(
        triggerAndWaitForResponse(responsePromise, async () => {
          setImmediate(() => rejectWait(new Error('wait aborted after close')));
          throw new Error('click failed');
        }),
        /click failed/,
      );
      await new Promise(resolve => setImmediate(resolve));
      assert.equal(unhandled.length, 0);
    } finally {
      process.off('unhandledRejection', onUnhandled);
    }
  });

  it('valid env overrides supersede stale invalid values in options.json', () => {
    const dir = mkdtempSync(join(tmpdir(), 'tokyo-gas-options-'));
    const file = join(dir, 'options.json');
    try {
      writeFileSync(file, JSON.stringify({
        username: 123,
        password: 456,
        api_token: 789,
        port: 'stale-port',
        log_level: 'stale-level',
      }));
      assert.deepEqual(loadOptions(file, {
        TOKYO_GAS_USERNAME: ' env-user ',
        TOKYO_GAS_PASSWORD: ' env-pass ',
        TOKYO_GAS_API_TOKEN: ' env-token ',
        PORT: '8081',
        LOG_LEVEL: 'debug',
      }), {
        username: 'env-user',
        password: ' env-pass ',
        api_token: 'env-token',
        port: 8081,
        log_level: 'debug',
      });
    } finally {
      rmSync(dir, { recursive: true, force: true });
    }
  });
});
