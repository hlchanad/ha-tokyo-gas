import { PinoLoggerOptions } from 'fastify/types/logger';
import fs from 'fs';

const ALLOWED_LOG_LEVELS = new Set(['trace', 'debug', 'info', 'warn', 'error', 'fatal']);

export class OptionsError extends Error {
  constructor(message: string) {
    super(message);
    this.name = 'OptionsError';
  }
}

export type Config = {
  username: string;
  password: string;
  api_token?: string;
  port: number;
  log_level: PinoLoggerOptions['level'];
};

let options: Config | undefined = undefined;

export function loadOptions(filePath = '/data/options.json'): Config {
  if (!fs.existsSync(filePath)) {
    throw new OptionsError('options.json is missing');
  }

  const content = fs.readFileSync(filePath, 'utf8');
  let parsedValue: unknown;
  try {
    parsedValue = JSON.parse(content);
  } catch {
    throw new OptionsError('options.json is invalid JSON');
  }
  if (typeof parsedValue !== 'object' || parsedValue === null || Array.isArray(parsedValue)) {
    throw new OptionsError('options.json must be a JSON object');
  }
  const parsed = parsedValue as Record<string, unknown>;
  for (const key of ['username', 'password'] as const) {
    if (typeof parsed[key] !== 'string' || !(parsed[key] as string).trim()) {
      throw new OptionsError(`Missing required option: ${key}`);
    }
  }
  if (parsed.api_token !== undefined && parsed.api_token !== null && typeof parsed.api_token !== 'string') {
    throw new OptionsError('Invalid option: api_token');
  }
  if (parsed.port !== undefined && (typeof parsed.port !== 'number' || !Number.isInteger(parsed.port) || parsed.port < 1 || parsed.port > 65535)) {
    throw new OptionsError('Invalid option: port');
  }
  if (
    parsed.log_level !== undefined
    && (typeof parsed.log_level !== 'string' || !ALLOWED_LOG_LEVELS.has(parsed.log_level))
  ) {
    throw new OptionsError('Invalid option: log_level');
  }
  const username = parsed.username as string;
  const password = parsed.password as string;
  const apiToken = typeof parsed.api_token === 'string' ? parsed.api_token.trim() : '';

  return {
    username: username.trim(),
    password,
    ...(apiToken ? { api_token: apiToken } : {}),
    port: typeof parsed.port === 'number' ? parsed.port : 8000,
    log_level: typeof parsed.log_level === 'string' ? parsed.log_level as Config['log_level'] : 'info',
  };
}

export function getOptions(): Config {
  if (!options) {
    options = loadOptions();
  }

  return options;
}
