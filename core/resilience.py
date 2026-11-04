"""Resilience helpers for UpTru 2.0 Meta API calls (muse-spark-1.3).

Exponential-backoff retries, token-bucket rate limiting, and error
translation for calls made through the shared Meta client.
"""

import functools
import random
import threading
import time

import requests

try:
    from core.meta_client import MetaClient
except ImportError:
    try:
        from .meta_client import MetaClient
    except ImportError:
        from meta_client import MetaClient

RETRYABLE_STATUSES = (429, 500, 502, 503, 504)


class MetaAPIError(Exception):
    def __init__(self, message, status_code=None):
        super().__init__(message)
        self.status_code = status_code


def _status_of(exc):
    if isinstance(exc, MetaAPIError):
        return exc.status_code
    response = getattr(exc, "response", None)
    return getattr(response, "status_code", None)


def is_retryable(exc, statuses=RETRYABLE_STATUSES):
    """True for transport failures and retryable HTTP statuses."""
    if isinstance(exc, MetaAPIError):
        return exc.status_code is None or exc.status_code in statuses
    if isinstance(exc, requests.RequestException):
        status = _status_of(exc)
        return status is None or status in statuses
    return False


def translate_errors(fn):
    """Convert requests failures into MetaAPIError. Apply inside retry."""
    @functools.wraps(fn)
    def wrapper(*args, **kwargs):
        try:
            return fn(*args, **kwargs)
        except MetaAPIError:
            raise
        except requests.HTTPError as exc:
            raise MetaAPIError("Meta API HTTP error: %s" % exc, _status_of(exc))
        except requests.RequestException as exc:
            raise MetaAPIError("Meta API request failed: %s" % exc, None)
    return wrapper


def retry_with_backoff(max_retries=3, base_delay=1.0, max_delay=30.0,
                       jitter=True, statuses=RETRYABLE_STATUSES):
    """Retry retryable failures with exponential backoff. Reraises the last."""
    def decorator(fn):
        @functools.wraps(fn)
        def wrapper(*args, **kwargs):
            attempt = 0
            while True:
                try:
                    return fn(*args, **kwargs)
                except Exception as exc:
                    if not is_retryable(exc, statuses) or attempt >= max_retries:
                        raise
                    delay = min(max_delay, base_delay * (2 ** attempt))
                    if jitter:
                        delay = delay * (0.5 + random.random())
                    time.sleep(delay)
                    attempt += 1
        return wrapper
    return decorator


class TokenBucket:
    """Thread-safe token bucket. Refill rate is tokens per second."""

    def __init__(self, capacity, refill_per_second):
        if capacity <= 0 or refill_per_second <= 0:
            raise ValueError("capacity and refill rate must be positive")
        self.capacity = float(capacity)
        self.refill_per_second = float(refill_per_second)
        self._tokens = float(capacity)
        self._updated = time.monotonic()
        self._lock = threading.Lock()

    def _refill(self):
        now = time.monotonic()
        elapsed = now - self._updated
        self._tokens = min(self.capacity,
                           self._tokens + elapsed * self.refill_per_second)
        self._updated = now

    def try_acquire(self, tokens=1):
        """Take tokens without waiting. Returns True on success."""
        with self._lock:
            self._refill()
            if self._tokens >= tokens:
                self._tokens -= tokens
                return True
            return False

    def acquire(self, tokens=1, timeout=None):
        """Block until tokens are available. Raises TimeoutError on timeout."""
        deadline = None if timeout is None else time.monotonic() + timeout
        while True:
            if self.try_acquire(tokens):
                return True
            if deadline is not None and time.monotonic() >= deadline:
                raise TimeoutError("Rate limiter timed out waiting for tokens.")
            time.sleep(0.05)


class ResilientClient:
    """Wraps a MetaClient with rate limiting plus retries. Delegates the rest."""

    def __init__(self, client=None, limiter=None, max_retries=3, base_delay=1.0):
        self.client = client if client is not None else MetaClient()
        self.limiter = limiter
        self.max_retries = max_retries
        self.base_delay = base_delay

    def __getattr__(self, name):
        return getattr(self.__dict__["client"], name)

    def _guarded(self, fn, *args, **kwargs):
        if self.limiter is not None:
            self.limiter.acquire()
        call = retry_with_backoff(max_retries=self.max_retries,
                                  base_delay=self.base_delay)(translate_errors(fn))
        return call(*args, **kwargs)

    def chat(self, *args, **kwargs):
        return self._guarded(self.client.chat, *args, **kwargs)

    def complete(self, *args, **kwargs):
        return self._guarded(self.client.complete, *args, **kwargs)

    def generate_text(self, *args, **kwargs):
        return self._guarded(self.client.generate_text, *args, **kwargs)

    def generate_image(self, *args, **kwargs):
        return self._guarded(self.client.generate_image, *args, **kwargs)
