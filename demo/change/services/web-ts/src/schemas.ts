// Request schemas. Every route parses its input with one of these first.

import { z } from "zod";

export const cartParamsSchema = z.object({
  cartId: z.string().uuid(),
});

export const addLineSchema = z.object({
  sku: z.string().min(1).max(40),
  quantity: z.number().int().min(1).max(100),
});

export const updateLineSchema = z.object({
  quantity: z.number().int().min(0).max(100),
});

export const lineParamsSchema = cartParamsSchema.extend({
  sku: z.string().min(1).max(40),
});

export const listCartsQuerySchema = z.object({
  limit: z.coerce.number().int().min(1).max(100).default(20),
  offset: z.coerce.number().int().min(0).default(0),
});

export const addressSchema = z.object({
  name: z.string().min(1).max(200),
  street: z.string().min(1).max(200),
  postalCode: z.string().min(2).max(12),
  city: z.string().min(1).max(100),
  country: z.string().length(2),
});

export const checkoutSchema = z.object({
  paymentMethodId: z.string().min(1).max(64),
  billingAddress: addressSchema,
});

export const paymentResultSchema = z.object({
  paymentId: z.string(),
  status: z.enum(["authorised", "declined", "requires_action"]),
  declineCode: z.string().nullable().default(null),
  redirectUrl: z.string().url().nullable().default(null),
});

export type CartParams = z.infer<typeof cartParamsSchema>;
export type LineParams = z.infer<typeof lineParamsSchema>;
export type AddLineInput = z.infer<typeof addLineSchema>;
export type UpdateLineInput = z.infer<typeof updateLineSchema>;
export type ListCartsQuery = z.infer<typeof listCartsQuerySchema>;
export type CheckoutInput = z.infer<typeof checkoutSchema>;
