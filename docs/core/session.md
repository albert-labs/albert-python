# Session

Every `Albert` client communicates through an `AlbertSession`, which owns the transport behavior for the SDK's calls: authentication, retries, timeouts, and proxy routing. File uploads and downloads using pre-signed storage URLs follow the session's timeout and proxy configuration. Uploads are also retried; downloads are not.

Most users never construct a session directly; the `Albert` client builds one and forwards `retries`, `timeout`, `headers`, `proxies`, and `proxy_resolver` to it. `Albert.from_token` accepts `timeout`, `headers`, `proxies`, and `proxy_resolver`. `Albert.from_sso` and `Albert.from_client_credentials` additionally accept `retries`; their proxy options also configure sign-in and token refresh calls. Construct an `AlbertSession` yourself only when you need full control, then pass it to `Albert(session=...)`.

::: albert.core.session.AlbertSession
    options:
      show_bases: false

## Proxy configuration

Proxy routing is configured when constructing the client or session. Both options below apply to every call the SDK makes, including file uploads and downloads.

When an existing `auth_manager` is supplied together with either proxy option, the client or session's proxy configuration replaces the manager's configuration. If both proxy options are omitted, the manager's own configuration is retained.

### Static proxies

If your network requires a fixed proxy, pass its URLs keyed by scheme:

```python
from albert import Albert

client = Albert(proxies={"https": "http://proxy.company.com:8080"})
```

Environment variables such as `HTTPS_PROXY` are also honored by default, so explicit `proxies` are only needed when the environment is not already configured.

### Per-call proxy resolution

If routing depends on the destination, pass a `proxy_resolver`: a callable that receives the full destination URL for each call and returns the proxy URL to use for that call, or `None` for a direct connection. A direct connection bypasses any proxy inherited from the environment and any static `proxies`.

When both are provided, the resolver's per-call decision takes precedence over static `proxies`.

### Example: PAC files with PyPAC

Some enterprise networks decide routing per destination with a PAC (Proxy Auto-Configuration) file. The SDK does not evaluate PAC files itself, but a short adapter bridges the [pypac](https://pypac.readthedocs.io/) library to `proxy_resolver`:

```bash
pip install pypac
```

```python
from pypac import get_pac
from pypac.resolver import ProxyResolver as PACProxyResolver

from albert import Albert


class PyPACResolver:
    """Decide the proxy for each call from a PAC file."""

    def __init__(self, url: str):
        pac = get_pac(url=url)
        if pac is None:
            raise ValueError(f"No PAC configuration found at {url!r}.")
        self._resolver = PACProxyResolver(pac)

    def __call__(self, url: str) -> str | None:
        proxies = self._resolver.get_proxy_for_requests(url)
        return proxies.get("https") or proxies.get("http") or None


client = Albert(proxy_resolver=PyPACResolver("https://proxy.company.com/proxy.pac"))
```

To discover the PAC configuration from the operating system proxy settings or network auto-discovery (WPAD) instead of an explicit URL, call `get_pac()` with no `url`.

Treat this recipe as a starting point: adapt it to your network's needs (PAC authentication, refresh policy, failure handling) and keep it with your application code.

!!! note
    Proxy configuration currently applies to the synchronous `Albert` client. The `AsyncAlbert` client does not support it yet.
