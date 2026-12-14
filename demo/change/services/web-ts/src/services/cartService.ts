// Cart use cases: read a cart, add, change and remove lines.

import { config } from "../config";
import { ConflictError, NotFoundError } from "../errors";
import { logger } from "../logger";
import { CartRepository } from "../repositories/cartRepository";
import { AuthUser, Cart, CartSummary, subtotalCents } from "../types";

export class CartService {
  constructor(private readonly carts: CartRepository) {}

  // Returns the cart only to its owner; anyone else gets a 404.
  // TODO: let support staff open any cart once roles are checked here
  async getCart(cartId: string, user: AuthUser): Promise<Cart> {
    const cart = await this.carts.findById(cartId);
    if (cart === null || cart.customerId !== user.id) {
      throw new NotFoundError("cart", cartId);
    }
    return cart;
  }

  summarise(cart: Cart): CartSummary {
    return {
      cartId: cart.id,
      lineCount: cart.lines.length,
      subtotalCents: subtotalCents(cart),
      currency: cart.currency,
      hasUnavailableLines: cart.lines.some((line) => line.quantity > line.availableQuantity),
    };
  }

  async addLine(cartId: string, user: AuthUser, sku: string, quantity: number): Promise<Cart> {
    const cart = await this.getCart(cartId, user);
    const product = await this.carts.findProduct(sku);
    if (product === null) {
      throw new NotFoundError("product", sku);
    }
    if (product.currency !== cart.currency) {
      throw new ConflictError(`product ${sku} is not sold in ${cart.currency}`);
    }
    const existing = cart.lines.find((line) => line.sku === sku);
    if (existing === undefined && cart.lines.length >= config.maxCartLines) {
      throw new ConflictError("the cart is full");
    }
    const newQuantity = (existing?.quantity ?? 0) + quantity;
    if (newQuantity > product.availableQuantity) {
      throw new ConflictError(`only ${product.availableQuantity} of ${sku} left`);
    }
    await this.carts.setQuantity(cartId, sku, newQuantity);
    logger.info("cart line added", { cartId, sku, quantity: newQuantity, customerId: user.id });
    return this.getCart(cartId, user);
  }

  async updateLine(cartId: string, user: AuthUser, sku: string, quantity: number): Promise<Cart> {
    const cart = await this.getCart(cartId, user);
    if (!cart.lines.some((line) => line.sku === sku)) {
      throw new NotFoundError("cart line", sku);
    }
    await this.carts.setQuantity(cartId, sku, quantity);
    return this.getCart(cartId, user);
  }

  async listCartIds(user: AuthUser, limit: number, offset: number): Promise<string[]> {
    return this.carts.listForCustomer(user.id, limit, offset);
  }

  // Empties the cart after a successful checkout, so the next visit starts fresh.
  async clearAfterCheckout(cartId: string, user: AuthUser): Promise<void> {
    await this.getCart(cartId, user);
    await this.carts.clear(cartId);
    logger.info("cart cleared after checkout", { cartId, customerId: user.id });
  }
}
