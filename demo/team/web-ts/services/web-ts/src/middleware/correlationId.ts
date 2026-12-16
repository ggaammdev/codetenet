// Gives every request a correlation ID that travels with it through the services
// it reaches. The ID comes from the caller's x-correlation-id header, or is made
// here when the caller sent none or one we can't use. It is kept for the rest of
// the request, so that calls and events can pass it on, and returned in the
// response's x-correlation-id header.

import { AsyncLocalStorage } from "node:async_hooks";
import { randomUUID } from "node:crypto";
import { NextFunction, Request, Response } from "express";

export const CORRELATION_HEADER = "x-correlation-id";

const USABLE_ID = /^[A-Za-z0-9-]{8,64}$/;
const storage = new AsyncLocalStorage<string>();

// Returns the correlation ID of the request being handled, or undefined outside a request.
export function correlationId(): string | undefined {
  return storage.getStore();
}

export function withCorrelationId(req: Request, res: Response, next: NextFunction): void {
  const incoming = req.header(CORRELATION_HEADER) ?? "";
  const id = USABLE_ID.test(incoming) ? incoming : randomUUID();
  res.setHeader(CORRELATION_HEADER, id);
  storage.run(id, () => next());
}
