"""Per-IP request throttling (fixed window, stored in Django's cache).

LocMemCache is per process: with several gunicorn workers, point CACHES at
Redis/Memcached so every worker shares the same counters.
"""
import logging
import time
from functools import wraps

from django.conf import settings
from django.core.cache import cache
from django.http import JsonResponse

log = logging.getLogger("security")


def client_ip(request):
    # Only trust X-Forwarded-For when a proxy we control sets it; otherwise a
    # client could send a fresh fake IP on every request and dodge the limit.
    if settings.TRUST_X_FORWARDED_FOR:
        forwarded = request.META.get("HTTP_X_FORWARDED_FOR", "")
        if forwarded:
            return forwarded.split(",")[-1].strip()
    return request.META.get("REMOTE_ADDR", "unknown")


def ratelimit(scope, limit, period=60):
    """Allow `limit` requests per `period` seconds per client IP for `scope`."""

    def decorator(view):
        @wraps(view)
        def wrapped(request, *args, **kwargs):
            if not settings.RATELIMIT_ENABLED:
                return view(request, *args, **kwargs)
            window = int(time.time() // period)
            key = f"rl:{scope}:{client_ip(request)}:{window}"
            cache.add(key, 0, period)
            try:
                count = cache.incr(key)
            except ValueError:  # key expired between add and incr
                cache.set(key, 1, period)
                count = 1
            if count > limit:
                log.warning("rate limit hit scope=%s ip=%s", scope, client_ip(request))
                response = JsonResponse(
                    {"error": "Too many requests. Please wait a minute and try again."}, status=429
                )
                response["Retry-After"] = str(period - int(time.time()) % period)
                return response
            return view(request, *args, **kwargs)

        return wrapped

    return decorator
