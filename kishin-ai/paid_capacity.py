"""Scope paid model reservations to one verified customer request."""

from contextvars import ContextVar

paid_customer = ContextVar("paid_customer", default=None)
