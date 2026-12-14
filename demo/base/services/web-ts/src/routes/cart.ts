// HTTP routes for carts. Every handler parses its input with a schema first.

import { Router } from "express";

import { requireUser } from "../middleware/auth";
import { addLineSchema, cartParamsSchema, lineParamsSchema, listCartsQuerySchema, updateLineSchema } from "../schemas";
import { CartService } from "../services/cartService";

export function cartRouter(carts: CartService): Router {
  const router = Router();
  router.use(requireUser);

  router.get("/carts", async (req, res, next) => {
    try {
      const { limit, offset } = listCartsQuerySchema.parse(req.query);
      res.json({ cartIds: await carts.listCartIds(req.user, limit, offset) });
    } catch (err) {
      next(err);
    }
  });

  router.get("/carts/:cartId", async (req, res, next) => {
    try {
      const { cartId } = cartParamsSchema.parse(req.params);
      const cart = await carts.getCart(cartId, req.user);
      res.json({ cart, summary: carts.summarise(cart) });
    } catch (err) {
      next(err);
    }
  });

  router.post("/carts/:cartId/lines", async (req, res, next) => {
    try {
      const { cartId } = cartParamsSchema.parse(req.params);
      const { sku, quantity } = addLineSchema.parse(req.body);
      const cart = await carts.addLine(cartId, req.user, sku, quantity);
      res.status(201).json({ cart, summary: carts.summarise(cart) });
    } catch (err) {
      next(err);
    }
  });

  router.patch("/carts/:cartId/lines/:sku", async (req, res, next) => {
    try {
      const { cartId, sku } = lineParamsSchema.parse(req.params);
      const { quantity } = updateLineSchema.parse(req.body);
      const cart = await carts.updateLine(cartId, req.user, sku, quantity);
      res.json({ cart, summary: carts.summarise(cart) });
    } catch (err) {
      next(err);
    }
  });

  return router;
}
