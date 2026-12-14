// Client for the orders service (services/orders-py).

import { config } from "../config";
import { UpstreamError } from "../errors";
import { logger } from "../logger";
import { Cart, Currency } from "../types";

export interface CreatedOrder {
  id: number;
  status: string;
  subtotalCents: number;
  totalCents: number;
  currency: Currency;
}

interface OrderResponse {
  id: number;
  status: string;
  subtotal_cents: number;
  total_cents: number;
  currency: Currency;
}

export class OrdersClient {
  constructor(private readonly baseUrl: string = config.ordersUrl) {}

  async createOrder(cart: Cart): Promise<CreatedOrder> {
    const body = {
      customer_id: cart.customerId,
      currency: cart.currency,
      lines: cart.lines.map((line) => ({ sku: line.sku, quantity: line.quantity })),
    };
    const response = await this.send("POST", "/orders", body);
    if (!response.ok) {
      throw new UpstreamError("orders", { cause: new Error(`HTTP ${response.status}`) });
    }
    const order = (await response.json()) as OrderResponse;
    logger.info("order created", { orderId: order.id, cartId: cart.id });
    return {
      id: order.id,
      status: order.status,
      subtotalCents: order.subtotal_cents,
      totalCents: order.total_cents,
      currency: order.currency,
    };
  }

  async cancelOrder(orderId: number): Promise<void> {
    const response = await this.send("POST", `/orders/${orderId}/cancel`);
    if (!response.ok) {
      throw new UpstreamError("orders", { cause: new Error(`HTTP ${response.status}`) });
    }
    logger.info("order cancelled", { orderId });
  }

  private async send(method: string, path: string, body?: unknown): Promise<Response> {
    try {
      return await fetch(`${this.baseUrl}${path}`, {
        method,
        headers: { "content-type": "application/json" },
        body: body === undefined ? undefined : JSON.stringify(body),
        signal: AbortSignal.timeout(config.httpTimeoutMs),
      });
    } catch (err) {
      throw new UpstreamError("orders", { cause: err });
    }
  }
}
