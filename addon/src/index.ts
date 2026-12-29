import dayjs from 'dayjs';
import timezone from 'dayjs/plugin/timezone';
import { buildServer } from './app';
import { getOptions, OptionsError } from './config';
import { TokyoGasScraper } from './tokyo-gas-scraper';

dayjs.extend(timezone);
dayjs.tz.setDefault(process.env.TZ ?? 'Asia/Tokyo');

let fastify: ReturnType<typeof buildServer>;
let port: number;
try {
  const options = getOptions();
  fastify = buildServer(options, TokyoGasScraper);
  port = options.port;
} catch (err) {
  console.error(err instanceof OptionsError ? err.message : 'Failed to initialize server');
  process.exit(1);
}

let shuttingDown = false;
for (const signal of ['SIGTERM', 'SIGINT'] as const) {
  process.on(signal, () => {
    if (shuttingDown) return;
    shuttingDown = true;
    fastify.close()
      .then(() => process.exit(0))
      .catch(() => process.exit(1));
  });
}

fastify.listen({ host: '0.0.0.0', port })
  .catch(err => {
    fastify.log.error({ err: { name: err?.name ?? 'Error' } }, 'Server failed to start');
    process.exit(1);
  });
