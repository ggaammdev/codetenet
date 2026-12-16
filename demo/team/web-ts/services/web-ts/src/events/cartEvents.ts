// Events the web API publishes when a cart changes, on the topic "web.carts.v1".
// The correlation ID of the request that caused an event goes in the message's
// x-correlation-id header.

import { logger } from "../logger";
import { CORRELATION_HEADER, correlationId } from "../middleware/correlationId";

export const CARTS_TOPIC = "web.carts.v1";

export interface CartEvent {
  type: "cart.line_added" | "cart.line_removed" | "cart.checked_out";
  cartId: string;
  customerId: number;
  sku?: string;
  quantity?: number;
  subtotalCents?: number;
}

export type Publish = (topic: string, event: CartEvent, headers: Record<string, string>) => Promise<void>;

export class CartEvents {
  constructor(private readonly publish: Publish) {}

  async lineAdded(cartId: string, customerId: number, sku: string, quantity: number): Promise<void> {
    await this.send({ type: "cart.line_added", cartId, customerId, sku, quantity });
  }

  async lineRemoved(cartId: string, customerId: number, sku: string): Promise<void> {
    await this.send({ type: "cart.line_removed", cartId, customerId, sku });
  }

  async checkedOut(cartId: string, customerId: number, subtotalCents: number): Promise<void> {
    await this.send({ type: "cart.checked_out", cartId, customerId, subtotalCents });
  }

  private async send(event: CartEvent): Promise<void> {
    const id = correlationId();
    const headers: Record<string, string> = id === undefined ? {} : { [CORRELATION_HEADER]: id };
    try {
      await this.publish(CARTS_TOPIC, event, headers);
    } catch (err) {
      logger.error("cart event not published", { type: event.type, cartId: event.cartId, err });
      throw err;
    }
  }
}
