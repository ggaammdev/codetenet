// Reads the signed session token and puts the signed-in user on `req.user`.

import { createHmac, timingSafeEqual } from "node:crypto";
import { NextFunction, Request, Response } from "express";

import { config } from "../config";
import { AuthUser } from "../types";

declare global {
  // eslint-disable-next-line @typescript-eslint/no-namespace
  namespace Express {
    interface Request {
      user: AuthUser;
    }
  }
}

function sign(payload: string): string {
  return createHmac("sha256", config.sessionSecret).update(payload).digest("base64url");
}

export function readSession(token: string): AuthUser | null {
  const [payload, signature] = token.split(".");
  if (!payload || !signature) {
    return null;
  }
  const expected = Buffer.from(sign(payload));
  const actual = Buffer.from(signature);
  if (expected.length !== actual.length || !timingSafeEqual(expected, actual)) {
    return null;
  }
  return JSON.parse(Buffer.from(payload, "base64url").toString("utf8")) as AuthUser;
}

export function requireUser(req: Request, res: Response, next: NextFunction): void {
  const header = req.header("authorization") ?? "";
  const user = header.startsWith("Bearer ") ? readSession(header.slice(7)) : null;
  if (user === null) {
    res.status(401).json({ error: "sign in first" });
    return;
  }
  req.user = user;
  next();
}
