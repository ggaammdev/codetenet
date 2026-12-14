// Domain types of the web API. Money is always in integer cents.

export type Currency = "EUR" | "GBP" | "SEK" | "PLN";

export interface Product {
  sku: string;
  name: string;
  unitPriceCents: number;
  currency: Currency;
  availableQuantity: number;
}

export interface CartLine {
  sku: string;
  name: string;
  quantity: number;
  unitPriceCents: number;
  availableQuantity: number;
}

export interface Cart {
  id: string;
  customerId: number;
  currency: Currency;
  lines: CartLine[];
  couponCode: string | null;
  updatedAt: Date;
}

export interface AuthUser {
  id: number;
  email: string;
  roles: string[];
}

export interface CartSummary {
  cartId: string;
  lineCount: number;
  subtotalCents: number;
  currency: Currency;
  hasUnavailableLines: boolean;
}

export interface Coupon {
  code: string;
  percentOff: number;
  expiresAt: Date | null;
  minimumOrderCents: number;
}

export type PaymentStatus = "authorised" | "declined" | "requires_action";

export interface PaymentResult {
  paymentId: string;
  status: PaymentStatus;
  declineCode: string | null;
  redirectUrl: string | null;
}

export function subtotalCents(cart: Cart): number {
  return cart.lines.reduce((sum, line) => sum + line.quantity * line.unitPriceCents, 0);
}
