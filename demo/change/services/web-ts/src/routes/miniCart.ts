// HTTP route for the mini cart in the shop header: the cart's lines and coupon.

import { Router } from "express";

import { requireUser } from "../middleware/auth";
import { cartParamsSchema } from "../schemas";
import { CartService } from "../services/cartService";

export function miniCartRouter(carts: CartService): Router {
  const router = Router();
  router.use(requireUser);

  router.get("/carts/:cartId/mini", (req, res, next) => {
    const params = cartParamsSchema.safeParse(req.params);
    if (!params.success) {
      next(params.error);
      return;
    }
    carts
      .getCart(params.data.cartId, req.user)
      .then((cart) => res.json({ cartId: cart.id, lines: cart.lines, couponCode: cart.couponCode }))
      .catch(next);
  });

  return router;
}
