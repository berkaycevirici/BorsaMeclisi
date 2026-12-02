import time
from typing import Any

_cache = {}

def get(key: str) -> Any:
    if has(key):
        return _cache[key]["value"]
    return None

def set(key: str, value: Any, ttl: int = 300):
    _cache[key] = {
        "value": value,
        "expires_at": time.time() + ttl
    }
    
def has(key: str) -> bool:
    if key in _cache:
        if time.time() < _cache[key]["expires_at"]:
            return True
        else:
            del _cache[key]
    return False

def get_cached_macro_fallback():
    return {
        "fed_funds_rate": 5.33,
        "cpi_yoy": 3.1,
        "10y_yield": 4.2,
        "dxy": 104.5,
        "unemployment_rate": 3.9
    }
