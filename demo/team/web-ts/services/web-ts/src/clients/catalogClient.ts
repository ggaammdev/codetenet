// Client for the catalog service, which owns products, prices and stock.
// Every call carries the request's correlation ID in the x-correlation-id header.

import { config } from "../config";
import { NotFoundError, UpstreamError } from "../errors";
import { CORRELATION_HEADER, correlationId } from "../middleware/correlationId";

export interface Availability {
  sku: string;
  availableQuantity: number;
}

interface AvailabilityResponse {
  sku: string;
  available_quantity: number;
}

export class CatalogClient {
  constructor(private readonly baseUrl: string = config.catalogUrl) {}

  async availability(sku: string): Promise<Availability> {
    const response = await this.get(`/products/${encodeURIComponent(sku)}/availability`);
    if (response.status === 404) {
      throw new NotFoundError("product", sku);
    }
    if (!response.ok) {
      throw new UpstreamError("catalog", { cause: new Error(`HTTP ${response.status}`) });
    }
    const body = (await response.json()) as AvailabilityResponse;
    return { sku: body.sku, availableQuantity: body.available_quantity };
  }

  private async get(path: string): Promise<Response> {
    const headers: Record<string, string> = { accept: "application/json" };
    const id = correlationId();
    if (id !== undefined) {
      headers[CORRELATION_HEADER] = id;
    }
    try {
      return await fetch(`${this.baseUrl}${path}`, {
        headers,
        signal: AbortSignal.timeout(config.httpTimeoutMs),
      });
    } catch (err) {
      throw new UpstreamError("catalog", { cause: err });
    }
  }
}
