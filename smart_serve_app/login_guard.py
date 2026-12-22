"""Limits repeated failed logins, using Django's cache."""
import hashlib

from django.conf import settings
from django.core.cache import cache

def _key(request, account):
    ip = request.META.get("REMOTE_ADDR", "")
    digest = hashlib.sha256(f"{ip}|{account}".lower().encode()).hexdigest()
    return f"login-fail:{digest}"

def is_locked(request, account):
    return cache.get(_key(request, account), 0) >= settings.LOGIN_MAX_ATTEMPTS

def record_failure(request, account):
    key = _key(request, account)
    if cache.add(key, 1, settings.LOGIN_LOCKOUT_SECONDS):
        return
    try:
        cache.incr(key)
    except ValueError:  # the entry expired between add() and incr()
        cache.set(key, 1, settings.LOGIN_LOCKOUT_SECONDS)

def clear_failures(request, account):
    cache.delete(_key(request, account))
