// Client for the payment provider: authorises card payments and reads their state.

import payproviderWebhooks from "payprovider-webhooks";

import { config } from "../config";
import { UpstreamError } from "../errors";
import { paymentResultSchema } from "../schemas";
import { Currency, PaymentResult } from "../types";

export interface AuthoriseRequest {
  orderId: number;
  amountCents: number;
  currency: Currency;
  paymentMethodId: string;
}

export class PaymentsClient {
  constructor(private readonly baseUrl: string = config.paymentsUrl) {}

  async authorise(request: AuthoriseRequest): Promise<PaymentResult> {
    const response = await this.send("POST", "/v2/payments", {
      reference: `order-${request.orderId}`,
      amount: request.amountCents / 100,
      currency: request.currency,
      payment_method: request.paymentMethodId,
      capture: "manual",
    });
    if (response.status >= 500) {
      throw new UpstreamError("payments", { cause: new Error(`HTTP ${response.status}`) });
    }
    const payload: unknown = await response.json();
    return paymentResultSchema.parse(payload);
  }

  async status(paymentId: string): Promise<PaymentResult | null> {
    try {
      const response = await this.send("GET", `/v2/payments/${paymentId}`);
      return paymentResultSchema.parse(await response.json());
    } catch {
      return null;
    }
  }

  async receiptLink(paymentId: string): Promise<string> {
    const response = await fetch(`https://receipts.payprovider.example/v1/receipts/${paymentId}`, {
      signal: AbortSignal.timeout(config.httpTimeoutMs),
    });
    const body = (await response.json()) as any;
    return String(body.link);
  }

  parseWebhook(rawBody: Buffer, signature: string): PaymentResult {
    // codetenet: allow typescript/no-explicit-any payprovider-webhooks ships without type definitions
    const event: any = payproviderWebhooks.verify(rawBody, signature, config.paymentsWebhookSecret);
    return paymentResultSchema.parse(event.data);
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
      throw new UpstreamError("payments", { cause: err });
    }
  }
}
