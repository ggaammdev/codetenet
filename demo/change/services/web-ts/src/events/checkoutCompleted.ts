// The "checkout.completed" event that the web API publishes after a paid checkout.
// Its JSON Schema is published in the event catalogue, and consumers validate
// incoming events with it, so it stays plain JSON Schema (draft 2020-12).

import { Currency } from "../types";

export interface CheckoutCompleted {
  orderId: number;
  cartId: string;
  customerId: number;
  totalCents: number;
  currency: Currency;
  completedAt: string;
}

export const checkoutCompletedSchema = {
  $schema: "https://json-schema.org/draft/2020-12/schema",
  $id: "urn:shop:event:checkout-completed:1",
  title: "checkout.completed",
  type: "object",
  required: ["orderId", "cartId", "customerId", "totalCents", "currency", "completedAt"],
  properties: {
    orderId: { type: "integer", minimum: 1 },
    cartId: { type: "string", format: "uuid" },
    customerId: { type: "integer", minimum: 1 },
    totalCents: { type: "integer", minimum: 0 },
    currency: { enum: ["EUR", "GBP", "SEK", "PLN"] },
    completedAt: { type: "string", format: "date-time" },
  },
} as const;
