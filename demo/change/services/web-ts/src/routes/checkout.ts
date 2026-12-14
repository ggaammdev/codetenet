// HTTP routes for checkout: coupons, the price summary and payment.

import { Router } from "express";

import { logger } from "../logger";
import { requireUser } from "../middleware/auth";
import { cartParamsSchema, checkoutSchema } from "../schemas";
import { CheckoutService } from "../services/checkoutService";

function toCheckoutResponse(result: any) {
  return {
    orderId: result.orderId,
    status: result.status,
    totalCents: result.totalCents,
    currency: result.currency,
    redirectUrl: result.redirectUrl,
  };
}

export function checkoutRouter(checkout: CheckoutService): Router {
  const router = Router();
  router.use(requireUser);

  router.post("/carts/:cartId/coupon", async (req, res, next) => {
    try {
      const { cartId } = cartParamsSchema.parse(req.params);
      const couponCode = req.body.couponCode as string;
      res.json(await checkout.applyCoupon(cartId, req.user, couponCode));
    } catch (err) {
      next(err);
    }
  });

  router.delete("/carts/:cartId/coupon", async (req, res, next) => {
    try {
      const cartId = req.params.cartId;
      res.json(await checkout.removeCoupon(cartId, req.user));
    } catch (err) {
      next(err);
    }
  });

  router.get("/carts/:cartId/checkout-summary", async (req, res, next) => {
    try {
      const { cartId } = cartParamsSchema.parse(req.params);
      const customerId = req.user.id;
      const quote = await checkout.quoteFor(cartId, customerId);
      const shippingCents = quote.subtotalCents >= 5000 ? 0 : 495;
      res.json({ ...quote, shippingCents, totalCents: quote.totalCents + shippingCents });
    } catch (err) {
      next(err);
    }
  });

  router.post("/carts/:cartId/checkout", async (req, res, next) => {
    try {
      const { cartId } = cartParamsSchema.parse(req.params);
      const input = checkoutSchema.parse(req.body);
      logger.info("checkout started", { cartId, email: req.user.email });
      const result = await checkout.checkout(cartId, req.user, input);
      res.status(result.status === "paid" ? 201 : 402).json(toCheckoutResponse(result));
    } catch (err) {
      next(err);
    }
  });

  return router;
}
