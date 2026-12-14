// Configuration of the web API, read once from the environment at start-up.
// The defaults are for local development with docker compose; staging and
// production set every address through the environment.

export interface Config {
  port: number;
  databaseUrl: string;
  ordersUrl: string;
  catalogUrl: string;
  paymentsUrl: string;
  paymentsWebhookSecret: string;
  sessionSecret: string;
  httpTimeoutMs: number;
  maxCartLines: number;
  logLevel: "debug" | "info" | "warn" | "error";
}

function readNumber(name: string, fallback: number): number {
  const raw = process.env[name];
  if (raw === undefined || raw === "") {
    return fallback;
  }
  const value = Number(raw);
  if (!Number.isFinite(value)) {
    throw new Error(`${name} must be a number, got "${raw}"`);
  }
  return value;
}

export const config: Config = {
  port: readNumber("PORT", 3000),
  databaseUrl: process.env.DATABASE_URL ?? "postgres://web:web@localhost:5432/web",
  ordersUrl: process.env.ORDERS_URL ?? "http://localhost:8000",
  catalogUrl: process.env.CATALOG_URL ?? "http://localhost:8082",
  paymentsUrl: process.env.PAYMENTS_URL ?? "http://localhost:8090",
  paymentsWebhookSecret: process.env.PAYMENTS_WEBHOOK_SECRET ?? "dev-only-webhook-secret",
  sessionSecret: process.env.SESSION_SECRET ?? "dev-only-secret",
  httpTimeoutMs: readNumber("HTTP_TIMEOUT_MS", 5000),
  maxCartLines: readNumber("MAX_CART_LINES", 50),
  logLevel: (process.env.LOG_LEVEL as Config["logLevel"]) ?? "info",
};
