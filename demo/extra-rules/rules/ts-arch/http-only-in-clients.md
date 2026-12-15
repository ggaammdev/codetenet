---
id: ts-arch/http-only-in-clients
title: Outgoing HTTP calls only in client classes
severity: should
languages: [typescript]
exclude: ["**/clients/**"]
---

Calls to other services and external APIs go through a client class in `src/clients/`, such as `OrdersClient` or `PaymentsClient`, which owns the base address, the timeout, the mapping of failures and the parsing of responses. Services call the client's methods; no other module sends HTTP requests itself.

This breaks the rule: `fetch(...)`, `axios`, `got`, `http.request(...)`, `https.request(...)` or any other HTTP client call in a service, route, repository, middleware, job or event module.

This doesn't break the rule:

- calling a client's methods (`this.payments.authorise(...)`, `this.orders.createOrder(cart)`), and creating clients in `src/server.ts`;
- Express's own objects for the requests this service receives: `req`, `res`, `res.json(...)`, `res.status(...)`, `next(...)`, `Router()`, `app.listen(...)`, and the `Request` and `Response` types imported from `express`;
- addresses that are only data or identifiers: the `$schema` of a JSON Schema, a `redirectUrl` field passed on to the browser, `z.string().url()` in a schema, or an address in `src/config.ts`.

## Why

When `fetch` calls are spread over services, each one picks its own timeout (or none), its own error handling and its own parsing, and a change to a provider's API means finding them all. A client class does this once, and a service can be tested with a fake client.

## Don't

```ts
export class CheckoutService {
  async createOrder(cart: Cart): Promise<CreatedOrder> {
    const response = await fetch(`${config.ordersUrl}/orders`, {
      method: "POST",
      body: JSON.stringify({ customer_id: cart.customerId }),
    });
    return (await response.json()) as CreatedOrder;
  }
}
```

## Do

```ts
export class CheckoutService {
  constructor(private readonly orders: OrdersClient) {}

  async createOrder(cart: Cart): Promise<CreatedOrder> {
    return this.orders.createOrder(cart);
  }
}
```
