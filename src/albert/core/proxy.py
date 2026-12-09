"""Per-call proxy resolution for the SDK's transport."""

from collections.abc import Callable

ProxyResolver = Callable[[str], str | None]
"""Decides the proxy for a single call.

Called with the full destination URL. Returns the proxy URL to use for that
call, or ``None`` for a direct connection. A direct connection bypasses
proxies inherited from the environment (for example ``HTTPS_PROXY``) and any
static ``proxies`` configured on the client or session.
"""

_DIRECT_PROXIES: dict[str, None] = {"http": None, "https": None, "all": None}
"""Explicit no-proxy mapping for a resolver's direct (``None``) decision.

``requests`` backfills proxies from the environment and the session's static
configuration unless every scheme key is already present, so a direct decision
is expressed as ``None`` values (which the merge drops) rather than an empty
mapping.
"""


def resolve_proxies(resolver: ProxyResolver, url: str) -> dict[str, str | None]:
    """Apply a proxy resolver to a destination URL.

    Returns the proxy mapping for the call: the resolved proxy URL keyed by
    scheme, or an explicit no-proxy mapping when the resolver decides on a
    direct connection.
    """
    proxy = resolver(url)
    if proxy:
        return {"http": proxy, "https": proxy}
    return dict(_DIRECT_PROXIES)
