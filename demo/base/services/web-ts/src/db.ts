// The PostgreSQL connection pool shared by the repositories.

import { Pool, PoolClient } from "pg";

import { config } from "./config";
import { logger } from "./logger";

export const pool = new Pool({
  connectionString: config.databaseUrl,
  max: 10,
  idleTimeoutMillis: 30_000,
});

pool.on("error", (err) => {
  logger.error("idle database client failed", { err });
});

// Runs `work` inside one transaction and rolls back when it throws.
export async function inTransaction<T>(work: (client: PoolClient) => Promise<T>): Promise<T> {
  const client = await pool.connect();
  try {
    await client.query("BEGIN");
    const result = await work(client);
    await client.query("COMMIT");
    return result;
  } catch (err) {
    await client.query("ROLLBACK");
    throw err;
  } finally {
    client.release();
  }
}
