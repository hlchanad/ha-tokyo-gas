import { createHash, timingSafeEqual } from 'crypto';
import dayjs from 'dayjs';
import Fastify, { FastifyInstance } from 'fastify';
import { Config } from './config';
import { Logger } from './types';

type Scraper = {
  verifyCredentials(): Promise<boolean>;
  fetchElectricityUsage(date: string): Promise<unknown[]>;
};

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
        properties: { date: { type: 'string', pattern: '^\\d{4}-\\d{2}-\\d{2}$' } },
        required: ['date'],
        additionalProperties: false,
      },
    },
  }, async (request, reply) => {
    const { date } = request.query as { date: string };
    const parsedDate = new Date(`${date}T00:00:00Z`);
    if (Number.isNaN(parsedDate.getTime()) || parsedDate.toISOString().slice(0, 10) !== date) {
      return reply.code(400).send({ error: 'invalid_date' });
    }
    try {
      return await withScrapeLock(async () => {
        const scraper = await createScraper(options.username, options.password, fastify.log);
        return scraper.fetchElectricityUsage(date);
      });
    } catch (error) {
      fastify.log.error({ err: { name: error instanceof Error ? error.name : 'Error' } }, 'Usage scrape failed');
      return reply.code(502).send({ error: 'scrape_failed' });
    }
  });

  return fastify;
}
