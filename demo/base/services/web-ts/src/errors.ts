// Errors raised on purpose, and the Express handler that turns them into responses.

import { NextFunction, Request, Response } from "express";
import { ZodError } from "zod";

import { logger } from "./logger";

export class NotFoundError extends Error {
  constructor(what: string, id: string | number) {
    super(`${what} ${id} not found`);
    this.name = "NotFoundError";
  }
}

export class ConflictError extends Error {
  constructor(message: string) {
    super(message);
    this.name = "ConflictError";
  }
}

export class UpstreamError extends Error {
  constructor(service: string, options?: { cause?: unknown }) {
    super(`${service} is unavailable`, options);
    this.name = "UpstreamError";
  }
}

export function errorHandler(err: unknown, req: Request, res: Response, _next: NextFunction): void {
  if (err instanceof ZodError) {
    res.status(400).json({ error: "invalid request", issues: err.issues });
    return;
  }
  if (err instanceof NotFoundError) {
    res.status(404).json({ error: err.message });
    return;
  }
  if (err instanceof ConflictError) {
    res.status(409).json({ error: err.message });
    return;
  }
  if (err instanceof UpstreamError) {
    logger.error("upstream call failed", { path: req.path, err });
    res.status(502).json({ error: err.message });
    return;
  }
  logger.error("unhandled error", { path: req.path, err });
  res.status(500).json({ error: "internal error" });
}
