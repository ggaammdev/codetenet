---
id: arch/no-business-logic-in-controllers
title: Keep business rules out of HTTP handlers
severity: should
languages: [python, typescript, java]
paths: ["**/api/**", "**/routes/**"]
---

HTTP handlers (FastAPI route functions, Express route handlers, Spring `@RestController` methods) only translate between HTTP and the service layer: they read the validated input, call a service, and turn the result into a response. Business rules live in the services.

Business rules are: computing prices, totals, shipping costs, discounts, refunds or taxes; deciding eligibility, such as refund windows, coupon validity or amount limits; changing the state of an order, cart or invoice; and loops over order or cart lines.

Not business rules: choosing the status code or error response from the service's result (`201` or `402`, `404` for a missing order), mapping a result to a response object, reading the current user, and defaults for paging.

## Why

Rules in handlers are duplicated by the next handler, the job or the message consumer that needs them, and they can only be tested through HTTP. In the service they exist once.

## Don't

```python
@router.post("/{order_id}/cancel")
def cancel_order(order_id: int, service: OrdersService = Depends(get_orders_service)) -> OrderOut:
    order = service.get_order(order_id)
    if order.status == OrderStatus.SHIPPED:
        raise HTTPException(status_code=409, detail="order already shipped")
    return OrderOut.from_order(service.cancel_order(order_id))
```

## Do

```python
@router.post("/{order_id}/cancel")
def cancel_order(order_id: int, service: OrdersService = Depends(get_orders_service)) -> OrderOut:
    return OrderOut.from_order(service.cancel_order(order_id))
```
