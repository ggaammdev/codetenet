---
id: ts-api/require-user-on-routers
title: Every router requires a signed-in user
severity: must
languages: [typescript]
paths: ["**/routes/**"]
---

Every router module in `src/routes/` protects all its routes with the `requireUser` middleware from `src/middleware/auth.ts`: the router function calls `router.use(requireUser)` right after `Router()`, before it registers the first route. Endpoints that must stay public, such as `/health`, are registered in `src/server.ts`, not in a router module.

This breaks the rule:

- a router function that registers routes without calling `router.use(requireUser)`;
- a route registered before the `router.use(requireUser)` call: Express runs middleware in order, so that route is public;
- a handler that checks the session itself instead (reading the `authorization` header, or testing whether `req.user` is set).

This doesn't break the rule: helper functions declared in the module outside the router function, such as one that maps a service result to a response; reading `req.user` in a handler, which the middleware has set; and handlers that don't use `req.user` at all, since the middleware still runs before them.

## Why

The cart and checkout routes act on a customer's own data. A route without `requireUser` answers anyone, and `req.user` is then missing, so the handler crashes or serves a cart to the wrong person. Applying the middleware once for the whole router means the next route added can't forget it.

## Don't

```ts
export function wishlistRouter(wishlists: WishlistService): Router {
  const router = Router();

  router.get("/wishlists", async (req, res, next) => {
    try {
      res.json({ wishlistIds: await wishlists.listIds(req.user) });
    } catch (err) {
      next(err);
    }
  });

  return router;
}
```

## Do

```ts
export function wishlistRouter(wishlists: WishlistService): Router {
  const router = Router();
  router.use(requireUser);

  router.get("/wishlists", async (req, res, next) => {
    try {
      res.json({ wishlistIds: await wishlists.listIds(req.user) });
    } catch (err) {
      next(err);
    }
  });

  return router;
}
```
