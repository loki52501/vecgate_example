"""
Shared rate-limiter instance.

Extracted into its own module to avoid circular imports between
``main.py`` (which mounts routers) and route modules (which need the
limiter for ``@limiter.limit(...)`` decorators).
"""

from slowapi import Limiter
from slowapi.util import get_remote_address

# Uses the client's real IP (respects X-Forwarded-For behind a proxy).
limiter = Limiter(key_func=get_remote_address)
