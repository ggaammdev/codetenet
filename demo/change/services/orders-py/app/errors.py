"""Errors the orders service raises on purpose.

The handlers in app.main turn them into HTTP responses: NotFound into 404,
any other DomainError into 409 and UpstreamError into 502.
"""


class DomainError(Exception):
    """A request breaks a business rule."""


class NotFound(DomainError):
    """The requested object does not exist."""


class OrderNotFound(NotFound):
    def __init__(self, order_id: int) -> None:
        super().__init__(f"order {order_id} not found")
        self.order_id = order_id


class InvalidOrderState(DomainError):
    def __init__(self, order_id: int, status: str) -> None:
        super().__init__(f"order {order_id} is {status}")
        self.order_id = order_id
        self.status = status


class UnknownProduct(DomainError):
    def __init__(self, sku: str) -> None:
        super().__init__(f"unknown product {sku}")
        self.sku = sku


class CouponNotFound(NotFound):
    def __init__(self, code: str) -> None:
        super().__init__(f"coupon {code} not found")
        self.code = code


class CouponNotApplicable(DomainError):
    def __init__(self, code: str, reason: str) -> None:
        super().__init__(f"coupon {code} can't be used: {reason}")
        self.code = code
        self.reason = reason


class RefundNotAllowed(DomainError):
    def __init__(self, order_id: int, reason: str) -> None:
        super().__init__(f"order {order_id} can't be refunded: {reason}")
        self.order_id = order_id
        self.reason = reason


class UpstreamError(Exception):
    """Another service failed or did not answer in time."""
