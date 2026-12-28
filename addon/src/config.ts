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

export function loadOptions(
  filePath = '/data/options.json',
  env: NodeJS.ProcessEnv = process.env,
): Config {
  let parsed: Record<string, unknown> = {};
  if (fs.existsSync(filePath)) {
    let parsedValue: unknown;
    try {
      parsedValue = JSON.parse(fs.readFileSync(filePath, 'utf8'));
    } catch {
      throw new OptionsError('options.json is invalid JSON');
    }
    if (typeof parsedValue !== 'object' || parsedValue === null || Array.isArray(parsedValue)) {
      throw new OptionsError('options.json must be a JSON object');
    }
    parsed = parsedValue as Record<string, unknown>;
  }

  const envValue = (key: string) => (env[key] ? env[key] : undefined);
  const environmentUsername = envValue('TOKYO_GAS_USERNAME')?.trim();
  const username = environmentUsername || parsed.username;
  const password = envValue('TOKYO_GAS_PASSWORD') ?? parsed.password;
  const environmentToken = envValue('TOKYO_GAS_API_TOKEN')?.trim();
  const rawToken = environmentToken || parsed.api_token;
  const rawPort = envValue('PORT');
  const rawLogLevel = envValue('LOG_LEVEL');
  let port: unknown = parsed.port ?? 8000;
  if (rawPort !== undefined) {
    if (!/^\d+$/.test(rawPort)) {
      throw new OptionsError('Invalid option: port');
    }
    port = Number(rawPort);
  }
  if (typeof port !== 'number' || !Number.isInteger(port) || port < 1 || port > 65535) {
    throw new OptionsError('Invalid option: port');
  }
  const logLevel = rawLogLevel ?? parsed.log_level ?? 'info';
  if (typeof logLevel !== 'string' || !ALLOWED_LOG_LEVELS.has(logLevel)) {
    throw new OptionsError('Invalid option: log_level');
  }
  if (typeof username !== 'string' || !username.trim()) {
    throw new OptionsError('Missing required option: username');
  }
  if (typeof password !== 'string' || !password.trim()) {
    throw new OptionsError('Missing required option: password');
  }
  if (rawToken !== undefined && rawToken !== null && typeof rawToken !== 'string') {
    throw new OptionsError('Invalid option: api_token');
  }
  const apiToken = typeof rawToken === 'string' ? rawToken.trim() : '';

  return {
    username: username.trim(),
    password,
    ...(apiToken ? { api_token: apiToken } : {}),
    port,
    log_level: logLevel as Config['log_level'],
  };
}

export function getOptions(): Config {
  if (!options) {
    options = loadOptions();
  }

  return options;
}
