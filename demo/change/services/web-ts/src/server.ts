// Entry point of the web API that the storefront talks to.

import express from "express";

import { config } from "./config";
import { errorHandler } from "./errors";
import { logger } from "./logger";
import { OrdersClient } from "./clients/ordersClient";
import { PaymentsClient } from "./clients/paymentsClient";
import { CartRepository } from "./repositories/cartRepository";
import { cartRouter } from "./routes/cart";
import { checkoutRouter } from "./routes/checkout";
import { CartService } from "./services/cartService";
import { CheckoutService } from "./services/checkoutService";

export function createApp(): express.Express {
  const app = express();
  app.disable("x-powered-by");
  app.use(express.json({ limit: "100kb" }));

  const cartRepository = new CartRepository();
  const carts = new CartService(cartRepository);
  const checkout = new CheckoutService(carts, cartRepository, new OrdersClient(), new PaymentsClient());
  app.use("/api", cartRouter(carts));
  app.use("/api", checkoutRouter(checkout));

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
