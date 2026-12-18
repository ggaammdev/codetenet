// Entry point of the web API that the storefront talks to.

import express from "express";

import { config } from "./config";
import { errorHandler } from "./errors";
import { logger } from "./logger";
import { withCorrelationId } from "./middleware/correlationId";
import { CartRepository } from "./repositories/cartRepository";
import { cartRouter } from "./routes/cart";
import { CartService } from "./services/cartService";

export function createApp(): express.Express {
  const app = express();
  app.disable("x-powered-by");
  app.use(withCorrelationId);
  app.use(express.json({ limit: "100kb" }));

  const carts = new CartService(new CartRepository());
  app.use("/api", cartRouter(carts));

  app.get("/health", (_req, res) => {
    res.json({ status: "ok" });
  });

  app.use(errorHandler);
  return app;
}

if (require.main === module) {
  const app = createApp();
  app.listen(config.port, () => {
    logger.info("web api listening", { port: config.port });
  });
}
