"""Sanitized AI-provider failure classes shared by AI product surfaces."""

from enum import StrEnum


class AiProviderFailureReason(StrEnum):
    RATE_LIMITED = "RATE_LIMITED"
    TIMEOUT = "TIMEOUT"
    AUTH_CONFIG = "AUTH_CONFIG"
    TRANSIENT = "TRANSIENT"
    PROVIDER_ERROR = "PROVIDER_ERROR"
