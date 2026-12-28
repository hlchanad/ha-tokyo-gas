import assert from 'node:assert/strict';
import playwright from 'playwright';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { URL_DASHBOARD, URL_ELECTRICITY_USAGE, URL_TOP_PAGE } from '../src/constant';
import { TokyoGasScraper } from '../src/tokyo-gas-scraper';
import type { Logger } from '../src/types';

function makeLogger(): Logger {
  return {
    info: vi.fn(),
    error: vi.fn(),
  };
}

describe('TokyoGasScraper Playwright flow', () => {
  afterEach(() => {
    vi.restoreAllMocks();
  });

  function mockBrowser(options: {
    loginSucceeds?: boolean;
    postDataSamples?: Array<string | null>;
    graphqlResponses?: Array<{ url: string; body: unknown }>;
    graphqlResponseBatches?: Array<Array<{ url: string; body: unknown }>>;
  } = {}) {
    const {
      loginSucceeds = true,
      postDataSamples = [],
      graphqlResponses = [],
      graphqlResponseBatches,
    } = options;
    const continued: Array<{ postData?: string }> = [];
    let routeHandler: ((route: unknown) => Promise<void>) | undefined;
    let responsePredicate: ((response: unknown) => Promise<boolean>) | undefined;
    let matchedResponses: Array<{ json: () => Promise<unknown> }> = [];
    let clickCount = 0;

    const page = {
      goto: vi.fn(async () => undefined),
      getByRole: vi.fn(() => ({
        first: () => ({ click: vi.fn(async () => undefined) }),
        click: vi.fn(async () => {
          const batch = graphqlResponseBatches?.[clickCount] ?? graphqlResponses;
          clickCount += 1;
          matchedResponses = [];
          for (const sample of postDataSamples) {
            if (routeHandler) {
              await routeHandler({
                request: () => ({ postData: () => sample }),
                continue: async (override?: { postData?: string }) => {
                  continued.push(override ?? {});
                },
              });
            }
          }
          for (const entry of batch) {
            const candidate = {
              url: () => entry.url,
              json: async () => entry.body,
            };
            if (responsePredicate && await responsePredicate(candidate)) {
              matchedResponses.push(candidate);
            }
          }
        }),
      })),
      waitForURL: vi.fn(async (url: string) => {
        if (!loginSucceeds && url === URL_DASHBOARD) {
          return new Promise(() => undefined);
        }
        return undefined;
      }),
      waitForSelector: vi.fn(async () => {
        if (loginSucceeds) {
          return new Promise(() => undefined);
        }
        return undefined;
      }),
      fill: vi.fn(async () => undefined),
      click: vi.fn(async () => undefined),
      route: vi.fn(async (_pattern: RegExp, handler: (route: unknown) => Promise<void>) => {
        routeHandler = handler;
      }),
      waitForResponse: vi.fn(async (predicate: (response: unknown) => Promise<boolean>) => {
        responsePredicate = predicate;
        await new Promise(resolve => setImmediate(resolve));
        return matchedResponses[0];
      }),
    };

    const close = vi.fn(async () => undefined);
    const launch = vi.spyOn(playwright.chromium, 'launch').mockResolvedValue({
      newContext: async () => ({ newPage: async () => page }),
      close,
    } as never);

    return { page, close, launch, continued };
  }

  it('verifyCredentials returns true on dashboard and false on error banner', async () => {
    const ok = mockBrowser({ loginSucceeds: true });
    const okScraper = await TokyoGasScraper('user', 'pass', makeLogger());
    expect(await okScraper.verifyCredentials()).toBe(true);
    expect(ok.page.fill).toHaveBeenCalledWith('input#loginId', 'user');
    expect(ok.page.fill).toHaveBeenCalledWith('input#password', 'pass');
    expect(ok.close).toHaveBeenCalledTimes(1);

    vi.restoreAllMocks();
    const bad = mockBrowser({ loginSucceeds: false });
    const badScraper = await TokyoGasScraper('user', 'wrong', makeLogger());
    expect(await badScraper.verifyCredentials()).toBe(false);
    expect(bad.close).toHaveBeenCalledTimes(1);
  });

  it('fetchElectricityUsage filters GraphQL requests, matches usage payload, and sorts rows', async () => {
    const mock = mockBrowser({
      postDataSamples: [
        null,
        'not-json',
        JSON.stringify('primitive'),
        JSON.stringify({ operationName: 'OtherQuery', variables: {} }),
        JSON.stringify({ operationName: 'HourlyElectricityUsage', variables: { targetDate: null } }),
      ],
      graphqlResponses: [
        { url: 'https://example.invalid/static.js', body: {} },
        { url: 'https://example.invalid/graphql', body: { data: { other: [] } } },
        {
          url: 'https://example.invalid/graphql',
          body: {
            data: {
              hourlyElectricityUsage: [
                { date: '2026-12-01T02:00:00+09:00', usage: 2 },
                { date: '2026-12-01T01:00:00+09:00', usage: 1 },
              ],
            },
          },
        },
      ],
    });
    const scraper = await TokyoGasScraper('user', 'pass', makeLogger());
    const rows = await scraper.fetchElectricityUsage('2026-12-01');
    assert.deepEqual(rows, [
      { date: '2026-12-01T01:00:00+09:00', usage: 1 },
      { date: '2026-12-01T02:00:00+09:00', usage: 2 },
    ]);
    expect(mock.continued).toHaveLength(5);
    expect(mock.continued[4]?.postData).toBe(JSON.stringify({
      operationName: 'HourlyElectricityUsage',
      variables: { targetDate: '2026-12-01' },
    }));
    expect(mock.close).toHaveBeenCalledTimes(1);
  });

  it('fetchElectricityUsageRange reuses one login and route across multiple dates', async () => {
    const mock = mockBrowser({
      postDataSamples: [
        JSON.stringify({ operationName: 'HourlyElectricityUsage', variables: { targetDate: null } }),
      ],
      graphqlResponseBatches: [
        [
          {
            url: 'https://example.invalid/graphql',
            body: {
              data: {
                hourlyElectricityUsage: [
                  { date: '2026-12-01T02:00:00+09:00', usage: 2 },
                ],
              },
            },
          },
        ],
        [
          {
            url: 'https://example.invalid/graphql',
            body: {
              data: {
                hourlyElectricityUsage: [
                  { date: '2026-12-02T01:00:00+09:00', usage: 3 },
                  { date: '2026-12-01T01:00:00+09:00', usage: 1 },
                ],
              },
            },
          },
        ],
      ],
    });
    const scraper = await TokyoGasScraper('user', 'pass', makeLogger());
    assert.deepEqual(await scraper.fetchElectricityUsageRange([]), []);
    expect(mock.launch).not.toHaveBeenCalled();

    const rows = await scraper.fetchElectricityUsageRange(['2026-12-01', '2026-12-02']);
    assert.deepEqual(rows, [
      { date: '2026-12-01T01:00:00+09:00', usage: 1 },
      { date: '2026-12-01T02:00:00+09:00', usage: 2 },
      { date: '2026-12-02T01:00:00+09:00', usage: 3 },
    ]);
    expect(mock.launch).toHaveBeenCalledTimes(1);
    expect(mock.page.goto.mock.calls.filter(call => call[0] === URL_TOP_PAGE)).toHaveLength(1);
    expect(mock.page.goto.mock.calls.filter(call => call[0] === URL_ELECTRICITY_USAGE)).toHaveLength(2);
    expect(mock.page.route).toHaveBeenCalledTimes(1);
    expect(mock.continued.map(entry => entry.postData)).toEqual([
      JSON.stringify({ operationName: 'HourlyElectricityUsage', variables: { targetDate: '2026-12-01' } }),
      JSON.stringify({ operationName: 'HourlyElectricityUsage', variables: { targetDate: '2026-12-02' } }),
    ]);
    expect(mock.close).toHaveBeenCalledTimes(1);
  });
});
