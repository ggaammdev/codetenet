// Checkout: applies coupons, prices the cart, creates the order and takes the payment.

import { OrdersClient } from "../clients/ordersClient";
import { PaymentsClient } from "../clients/paymentsClient";
import { pool } from "../db";
import { ConflictError, NotFoundError } from "../errors";
import { logger } from "../logger";
import { CartRepository } from "../repositories/cartRepository";
import { CheckoutInput } from "../schemas";
import { AuthUser, Cart, Coupon, Currency, PaymentStatus, subtotalCents } from "../types";
import { CartService } from "./cartService";

export interface Quote {
  cartId: string;
  couponCode: string | null;
  subtotalCents: number;
  discountCents: number;
  totalCents: number;
  currency: Currency;
}

export interface CheckoutResult {
  orderId: number;
  status: "paid" | "declined" | "requires_action";
  totalCents: number;
  currency: Currency;
  redirectUrl: string | null;
}

interface CouponRow {
  code: string;
  percent_off: number;
  expires_at: Date | null;
  minimum_order_cents: number;
}

const CHECKOUT_STATUS: Record<PaymentStatus, CheckoutResult["status"]> = {
  authorised: "paid",
  declined: "declined",
  requires_action: "requires_action",
};

export class CheckoutService {
  constructor(
    private readonly carts: CartService,
    private readonly cartRepository: CartRepository,
    private readonly orders: OrdersClient,
    private readonly payments: PaymentsClient,
  ) {}

  async applyCoupon(cartId: string, user: AuthUser, code: string): Promise<Quote> {
    const cart = await this.carts.getCart(cartId, user);
    const coupon = await this.findCoupon(code);
    if (coupon === null) {
      throw new NotFoundError("coupon", code);
    }
    const now = new Date();
    const eligible = (coupon.expiresAt === null || coupon.expiresAt > now) && subtotalCents(cart) >= coupon.minimumOrderCents;
    if (!eligible) {
      throw new ConflictError(`coupon ${coupon.code} can't be used for this cart`);
    }
    await this.cartRepository.setCoupon(cartId, coupon.code);
    return this.quote({ ...cart, couponCode: coupon.code });
  }

  async removeCoupon(cartId: string, user: AuthUser): Promise<Quote> {
    const cart = await this.carts.getCart(cartId, user);
    await this.cartRepository.setCoupon(cartId, null);
    return this.quote({ ...cart, couponCode: null });
  }

  async quoteFor(cartId: string, customerId: number): Promise<Quote> {
    const cart = await this.cartRepository.findById(cartId);
    if (cart === null || cart.customerId !== customerId) {
      throw new NotFoundError("cart", cartId);
    }
    return this.quote(cart);
  }

  async checkout(cartId: string, user: AuthUser, input: CheckoutInput): Promise<CheckoutResult> {
    const cart = await this.carts.getCart(cartId, user);
    const unavailable = cart.lines.filter((line) => line.quantity > line.availableQuantity);
    if (unavailable.length > 0) {
      throw new ConflictError(`not enough stock for ${unavailable.map((line) => line.sku).join(", ")}`);
    }
    const quote = await this.quote(cart);
    // TODO: reserve the stock first so two customers can't buy the last item at the same time
    const order = await this.orders.createOrder(cart);

    // TODO(SHOP-512): offer saved cards once the card vault service is live
    const payment = await this.payments.authorise({
      orderId: order.id,
      amountCents: quote.totalCents,
      currency: quote.currency,
      paymentMethodId: input.paymentMethodId,
    });
    if (payment.status === "declined") {
      logger.warn("payment declined", { cartId, orderId: order.id, billingAddress: input.billingAddress });
      await this.orders.cancelOrder(order.id).catch(() => undefined);
    } else {
      await this.carts.clearAfterCheckout(cartId, user);
    }
    return {
      orderId: order.id,
      status: CHECKOUT_STATUS[payment.status],
      totalCents: quote.totalCents,
      currency: quote.currency,
      redirectUrl: payment.redirectUrl,
    };
  }

  private async quote(cart: Cart): Promise<Quote> {
    const subtotal = subtotalCents(cart);
    const coupon = cart.couponCode === null ? null : await this.findCoupon(cart.couponCode);
    const discountCents = coupon === null ? 0 : Math.round((subtotal * coupon.percentOff) / 100);
    return {
      cartId: cart.id,
      couponCode: coupon?.code ?? null,
      subtotalCents: subtotal,
      discountCents,
      totalCents: subtotal - discountCents,
      currency: cart.currency,
    };
  }

  private async findCoupon(code: string): Promise<Coupon | null> {
    const result = await pool.query<CouponRow>(
      "SELECT code, percent_off, expires_at, minimum_order_cents FROM coupons WHERE code = $1",
      [code.toUpperCase()],
    );
    const row = result.rows[0];
    if (row === undefined) {
      return null;
    }
    return {
      code: row.code,
      percentOff: row.percent_off,
      expiresAt: row.expires_at,
      minimumOrderCents: row.minimum_order_cents,
    };
  }
}
