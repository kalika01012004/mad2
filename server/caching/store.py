"""Fault-tolerant cache manager with Redis primary and in-memory TTL fallback."""

import fnmatch
import json
import time
import redis
from flask import current_app

_redis_client = None
_fallback_store = None
_active_mode = "init"
_last_redis_retry = 0.0
_last_error = None
_metrics = {
    "hits": 0,
    "misses": 0,
    "sets": 0,
    "invalidations": 0,
    "fallback_events": 0,
}


class InMemoryFallbackStore:
    def __init__(self):
        self.data = {}

    def get(self, key):
        entry = self.data.get(key)
        if not entry:
            return None
        val, exp = entry
        if exp and time.time() > exp:
            self.data.pop(key, None)
            return None
        return val

    def set(self, key, val, ex=None):
        exp = (time.time() + float(ex)) if ex else None
        self.data[key] = (val, exp)
        return True

    def keys(self, pattern="*"):
        now = time.time()
        out = []
        for k, (_, exp) in list(self.data.items()):
            if exp and now > exp:
                self.data.pop(k, None)
            elif fnmatch.fnmatch(k, pattern):
                out.append(k)
        return out

    def delete(self, *keys):
        count = 0
        for k in keys:
            if k in self.data:
                del self.data[k]
                count += 1
        return count

    def flushdb(self):
        self.data.clear()
        return True


def _get_fallback_store():
    global _fallback_store
    if _fallback_store is None:
        _fallback_store = InMemoryFallbackStore()
    return _fallback_store


def _activate_fallback(reason):
    global _redis_client, _active_mode, _last_error, _last_redis_retry
    _redis_client = None
    _active_mode = "memory_fallback"
    _last_error = str(reason)
    _last_redis_retry = time.time()
    _metrics["fallback_events"] += 1
    return _get_fallback_store()


def resolve_cache_backend():
    global _redis_client, _active_mode, _last_redis_retry, _last_error
    if _redis_client is not None:
        return _redis_client

    cooldown = 30
    url = "redis://localhost:6379/0"
    try:
        if current_app:
            url = current_app.config.get("REDIS_URL", url)
            cooldown = int(current_app.config.get("CACHE_RETRY_COOLDOWN_SECONDS", 30))
    except RuntimeError:
        pass

    if _active_mode == "memory_fallback" and (time.time() - _last_redis_retry) < cooldown:
        return _get_fallback_store()

    try:
        client = redis.Redis.from_url(
            url,
            decode_responses=True,
            socket_connect_timeout=0.5,
            socket_timeout=0.5,
        )
        client.ping()
        _redis_client = client
        _active_mode = "redis"
        _last_error = None
        return _redis_client
    except Exception as exc:
        return _activate_fallback(exc)


def fetch_cached(key):
    backend = resolve_cache_backend()
    try:
        raw = backend.get(key)
        if raw is not None:
            _metrics["hits"] += 1
            return json.loads(raw)
        _metrics["misses"] += 1
        return None
    except Exception as exc:
        fb = _activate_fallback(exc)
        raw = fb.get(key)
        if raw is not None:
            _metrics["hits"] += 1
            return json.loads(raw)
        _metrics["misses"] += 1
        return None


def store_cached(key, value, timeout=None):
    backend = resolve_cache_backend()
    if timeout is None:
        try:
            timeout = current_app.config.get("CACHE_DEFAULT_TIMEOUT", 120)
        except RuntimeError:
            timeout = 120
    payload = json.dumps(value, default=str)
    try:
        backend.set(key, payload, ex=timeout)
        _metrics["sets"] += 1
    except Exception as exc:
        fb = _activate_fallback(exc)
        fb.set(key, payload, ex=timeout)
        _metrics["sets"] += 1


def purge_cache_prefixes(*prefixes):
    backend = resolve_cache_backend()
    try:
        for prefix in prefixes:
            matched = backend.keys(f"{prefix}*")
            if matched:
                backend.delete(*matched)
                _metrics["invalidations"] += len(matched)
    except Exception as exc:
        fb = _activate_fallback(exc)
        for prefix in prefixes:
            matched = fb.keys(f"{prefix}*")
            if matched:
                fb.delete(*matched)
                _metrics["invalidations"] += len(matched)


def flush_all_cache():
    backend = resolve_cache_backend()
    try:
        backend.flushdb()
        _metrics["invalidations"] += 1
    except Exception as exc:
        fb = _activate_fallback(exc)
        fb.flushdb()
        _metrics["invalidations"] += 1


def get_cache_metrics():
    backend = resolve_cache_backend()
    total_keys = 0
    try:
        total_keys = len(backend.keys("*"))
    except Exception:
        total_keys = len(_get_fallback_store().keys("*"))

    lookups = _metrics["hits"] + _metrics["misses"]
    hit_rate = round((_metrics["hits"] / lookups) * 100.0, 1) if lookups > 0 else 0.0
    return {
        "mode": _active_mode,
        "active_keys": total_keys,
        "hits": _metrics["hits"],
        "misses": _metrics["misses"],
        "sets": _metrics["sets"],
        "invalidations": _metrics["invalidations"],
        "fallback_events": _metrics["fallback_events"],
        "hit_rate_pct": hit_rate,
        "last_error": _last_error,
    }
