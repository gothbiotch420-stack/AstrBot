"""Scope paid model reservations to one verified customer request."""

from contextvars import ContextVar

paid_customer = ContextVar("paid_customer", default=None)

# Only the authenticated customer dispatcher enters this scope.
preview_customer = ContextVar("preview_customer", default=False)
