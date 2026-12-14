// Reads and writes carts and their lines.

import { PoolClient } from "pg";

import { inTransaction, pool } from "../db";
import { Cart, CartLine, Currency, Product } from "../types";

interface CartRow {
  id: string;
  customer_id: number;
  currency: Currency;
  coupon_code: string | null;
  updated_at: Date;
}

interface CartLineRow {
  sku: string;
  name: string;
  quantity: number;
  unit_price_cents: number;
  available_quantity: number;
}

function toLine(row: CartLineRow): CartLine {
  return {
    sku: row.sku,
    name: row.name,
    quantity: row.quantity,
    unitPriceCents: row.unit_price_cents,
    availableQuantity: row.available_quantity,
  };
}

export class CartRepository {
  async findById(cartId: string): Promise<Cart | null> {
    const carts = await pool.query<CartRow>("SELECT id, customer_id, currency, coupon_code, updated_at FROM carts WHERE id = $1", [cartId]);
    if (carts.rowCount === 0) {
      return null;
    }
    const lines = await pool.query<CartLineRow>(
      `SELECT l.sku, p.name, l.quantity, p.unit_price_cents, p.available_quantity
         FROM cart_lines l JOIN products p ON p.sku = l.sku
        WHERE l.cart_id = $1 ORDER BY l.position`,
      [cartId],
    );
    const row = carts.rows[0];
    return {
      id: row.id,
      customerId: row.customer_id,
      currency: row.currency,
      lines: lines.rows.map(toLine),
      couponCode: row.coupon_code,
      updatedAt: row.updated_at,
    };
  }

  async findProduct(sku: string): Promise<Product | null> {
    const result = await pool.query<{ sku: string; name: string; unit_price_cents: number; currency: Currency; available_quantity: number }>(
      "SELECT sku, name, unit_price_cents, currency, available_quantity FROM products WHERE sku = $1",
      [sku],
    );
    const row = result.rows[0];
    if (row === undefined) {
      return null;
    }
    return {
      sku: row.sku,
      name: row.name,
      unitPriceCents: row.unit_price_cents,
      currency: row.currency,
      availableQuantity: row.available_quantity,
    };
  }

  async setQuantity(cartId: string, sku: string, quantity: number): Promise<void> {
    await inTransaction(async (client: PoolClient) => {
      if (quantity === 0) {
        await client.query("DELETE FROM cart_lines WHERE cart_id = $1 AND sku = $2", [cartId, sku]);
      } else {
        await client.query(
          `INSERT INTO cart_lines (cart_id, sku, quantity) VALUES ($1, $2, $3)
           ON CONFLICT (cart_id, sku) DO UPDATE SET quantity = EXCLUDED.quantity`,
          [cartId, sku, quantity],
        );
      }
      await client.query("UPDATE carts SET updated_at = now() WHERE id = $1", [cartId]);
    });
  }

  async setCoupon(cartId: string, couponCode: string | null): Promise<void> {
    await pool.query("UPDATE carts SET coupon_code = $2, updated_at = now() WHERE id = $1", [cartId, couponCode]);
  }

  async clear(cartId: string): Promise<void> {
    await inTransaction(async (client: PoolClient) => {
      await client.query("DELETE FROM cart_lines WHERE cart_id = $1", [cartId]);
      await client.query("UPDATE carts SET coupon_code = NULL, updated_at = now() WHERE id = $1", [cartId]);
    });
  }

  async listForCustomer(customerId: number, limit: number, offset: number): Promise<string[]> {
    const result = await pool.query<{ id: string }>(
      "SELECT id FROM carts WHERE customer_id = $1 ORDER BY updated_at DESC LIMIT $2 OFFSET $3",
      [customerId, limit, offset],
    );
    return result.rows.map((row) => row.id);
  }
}
