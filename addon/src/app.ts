import { createHash, timingSafeEqual } from 'crypto';
import dayjs from 'dayjs';
import Fastify, { FastifyInstance } from 'fastify';
import { Config } from './config';
import { Logger } from './types';

const MAX_RANGE_DAYS = 90;
const MS_PER_DAY = 86_400_000;

type Scraper = {
  verifyCredentials(): Promise<boolean>;
  fetchElectricityUsage(date: string): Promise<unknown[]>;
  fetchElectricityUsageRange(dates: string[]): Promise<unknown[]>;
};

function parseIsoDate(value: string): Date | null {
  const parsed = new Date(`${value}T00:00:00Z`);
  if (Number.isNaN(parsed.getTime()) || parsed.toISOString().slice(0, 10) !== value) {
    return null;
  }
  return parsed;
}

function expandDateRange(start: Date, end: Date): string[] {
  const dates: string[] = [];
  const cursor = new Date(start.getTime());
  while (cursor.getTime() <= end.getTime()) {
    dates.push(cursor.toISOString().slice(0, 10));
    cursor.setUTCDate(cursor.getUTCDate() + 1);
  }
  return dates;
}

type CreateScraper = (username: string, password: string, logger: Logger) => Promise<Scraper>;

export function buildServer(
  options: Config,
  createScraper: CreateScraper,
  loggerStream?: NodeJS.WritableStream,
): FastifyInstance {
  let scrapeQueue: Promise<void> = Promise.resolve();
  const withScrapeLock = <T>(operation: () => Promise<T>): Promise<T> => {
    const current = scrapeQueue.then(operation, operation);
    scrapeQueue = current.then(() => undefined, () => undefined);
    return current;
  };

  const fastify = Fastify({
    ajv: { customOptions: { removeAdditional: false } },
    logger: {
      level: options.log_level ?? 'info',
      stream: loggerStream,
      timestamp: () => `,"time":"${dayjs().format('YYYY-MM-DD HH:mm:ss')}"`,
      formatters: {
        level: level => ({ level }),
      },
      serializers: {
        req: request => ({ method: request.method, url: request.url.split('?')[0] }),
      },
      redact: {
        paths: [
          'req.headers.authorization', '*.password', '*.username', '*.api_token',
          'password', 'username', 'api_token',
        ],
        censor: '[REDACTED]',
      },
    },
  });

  if (options.api_token) {
    const expected = createHash('sha256').update(options.api_token).digest();
    fastify.addHook('onRequest', async (request, reply) => {
      const authorization = request.headers.authorization ?? '';
      const match = /^Bearer (.+)$/.exec(authorization);
      const supplied = createHash('sha256').update(match?.[1] ?? '').digest();
      if (!match || !timingSafeEqual(expected, supplied)) {
        return reply.code(401).send({ error: 'unauthorized' });
      }
    });
  }

  fastify.register(async (loginRoutes) => {
    loginRoutes.addContentTypeParser(
      'application/octet-stream',
      { parseAs: 'buffer' },
      (_request, body, done) => {
        if ((body as Buffer).length > 0) {
          const error = Object.assign(
            new Error('Unsupported Media Type: application/octet-stream'),
            { statusCode: 415, code: 'FST_ERR_CTP_INVALID_MEDIA_TYPE' },
          );
          done(error);
          return;
        }
        done(null, undefined);
      },
    );

    loginRoutes.post('/login', async (_request, reply) => {
      try {
        const valid = await withScrapeLock(async () => {
          const scraper = await createScraper(options.username, options.password, fastify.log);
          return scraper.verifyCredentials();
        });
        if (!valid) {
          return reply.code(401).send({ error: 'invalid_credentials' });
        }
        return reply.code(204).send();
      } catch (error) {
        fastify.log.error({ err: { name: error instanceof Error ? error.name : 'Error' } }, 'Login scrape failed');
        return reply.code(502).send({ error: 'scrape_failed' });
      }
    });
  });

  fastify.get('/electricity-usages', {
    schema: {
      querystring: {
        type: 'object',
        properties: {
          date: { type: 'string', pattern: '^\\d{4}-\\d{2}-\\d{2}$' },
          start_date: { type: 'string', pattern: '^\\d{4}-\\d{2}-\\d{2}$' },
          end_date: { type: 'string', pattern: '^\\d{4}-\\d{2}-\\d{2}$' },
        },
        additionalProperties: false,
      },
    },
  }, async (request, reply) => {
    const { date, start_date: startDate, end_date: endDate } = request.query as {
      date?: string;
      start_date?: string;
      end_date?: string;
    };
    const hasSingle = date !== undefined;
    const hasRange = startDate !== undefined || endDate !== undefined;
    if (hasSingle === hasRange) {
      return reply.code(400).send({ error: 'invalid_date_query' });
    }

    let singleDate: string | undefined;
    let rangeDates: string[] | undefined;

    if (hasSingle) {
      if (!parseIsoDate(date)) {
        return reply.code(400).send({ error: 'invalid_date' });
      }
      singleDate = date;
    } else {
      if (!startDate || !endDate) {
        return reply.code(400).send({ error: 'invalid_date_range' });
      }
      const parsedStart = parseIsoDate(startDate);
      const parsedEnd = parseIsoDate(endDate);
      if (!parsedStart || !parsedEnd) {
        return reply.code(400).send({ error: 'invalid_date' });
      }
      if (parsedStart.getTime() > parsedEnd.getTime()) {
        return reply.code(400).send({ error: 'invalid_date_range' });
      }
      const spanDays = Math.round((parsedEnd.getTime() - parsedStart.getTime()) / MS_PER_DAY) + 1;
      if (spanDays > MAX_RANGE_DAYS) {
        return reply.code(400).send({ error: 'date_range_too_large' });
      }
      rangeDates = expandDateRange(parsedStart, parsedEnd);
    }

    try {
      return await withScrapeLock(async () => {
        const scraper = await createScraper(options.username, options.password, fastify.log);
        if (rangeDates) {
          return scraper.fetchElectricityUsageRange(rangeDates);
        }
        return scraper.fetchElectricityUsage(singleDate as string);
      });
    } catch (error) {
      fastify.log.error({ err: { name: error instanceof Error ? error.name : 'Error' } }, 'Usage scrape failed');
      return reply.code(502).send({ error: 'scrape_failed' });
    }
  });

  return fastify;
}
