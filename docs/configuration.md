# Configuration

Configure the SDK with environment variables, with options passed to `Albert(...)`, or both.
When a setting has both, the value passed in code is used.

## At a glance

| Setting | Environment variable | `Albert(...)` option | Default |
|---|---|---|---|
| Albert URL | `ALBERT_BASE_URL` | `base_url` | `https://app.albertinvent.com` |
| Static token | `ALBERT_TOKEN` | `token` | Not set |
| Client credentials | `ALBERT_CLIENT_ID`, `ALBERT_CLIENT_SECRET` | `auth_manager` | Not set |
| Log level | `ALBERT_LOG_LEVEL` | n/a | `WARNING` |
| Timeout | n/a | `timeout` | 10 s to connect, 300 s to read |
| Retries | n/a | `retries` | 3 |
| Extra headers | n/a | `headers` | Not set |
| Proxy | n/a | `proxies`, `proxy_resolver` | Direct connection |

## Setting environment variables

=== "macOS / Linux"

    ```bash
    export ALBERT_BASE_URL=https://app.albertinvent.com
    export ALBERT_CLIENT_ID=my-client-id
    export ALBERT_CLIENT_SECRET=my-client-secret
    export ALBERT_LOG_LEVEL=INFO
    ```

    To set a variable for a single run:

    ```bash
    ALBERT_LOG_LEVEL=DEBUG python my_script.py
    ```

=== "Windows (CMD)"

    ```cmd
    set ALBERT_BASE_URL=https://app.albertinvent.com
    set ALBERT_CLIENT_ID=my-client-id
    set ALBERT_CLIENT_SECRET=my-client-secret
    set ALBERT_LOG_LEVEL=INFO
    ```

    `set` applies to the current window. To keep a value for new windows, use `setx`, for
    example `setx ALBERT_LOG_LEVEL INFO`.

=== "Windows (PowerShell)"

    ```powershell
    $env:ALBERT_BASE_URL="https://app.albertinvent.com"
    $env:ALBERT_CLIENT_ID="my-client-id"
    $env:ALBERT_CLIENT_SECRET="my-client-secret"
    $env:ALBERT_LOG_LEVEL="INFO"
    ```

## Albert URL

The SDK uses the first of these that is set:

1. `base_url` passed to `Albert(...)`.
2. The URL of the `auth_manager` you pass (client credentials or SSO).
3. The `ALBERT_BASE_URL` environment variable.
4. `https://app.albertinvent.com`.

If you pass both `base_url` and an `auth_manager`, the two URLs must match.

## Authentication

This section covers the settings that come from the environment. See
[Authentication](authentication.md) for every sign-in option, including browser-based SSO.

**Client credentials.** Set `ALBERT_CLIENT_ID`, `ALBERT_CLIENT_SECRET` and `ALBERT_BASE_URL`,
then load them with `from_env()`:

```python
from albert import Albert, AlbertClientCredentials

client = Albert(auth_manager=AlbertClientCredentials.from_env())
```

!!! note
    `from_env()` needs all three variables, including `ALBERT_BASE_URL`. If any is missing,
    it returns `None`. `Albert(...)` then falls back to `ALBERT_TOKEN`, or raises a
    `ValueError` when no token is set either.

**Static token.** When you create `Albert()` without a `token`, the SDK reads `ALBERT_TOKEN`:

```python
from albert import Albert

client = Albert()  # uses ALBERT_TOKEN and ALBERT_BASE_URL
```

If you also pass an `auth_manager`, the auth manager is used and the token is ignored. Static
tokens expire, so use client credentials for scripts and services that run unattended.

## Logging

`ALBERT_LOG_LEVEL` sets how much the SDK logs: `DEBUG`, `INFO`, `WARNING` (the default),
`ERROR` or `CRITICAL`. The value is case-insensitive.

The level is read when the SDK is imported, so set the variable before importing `albert`. An
unknown value prints a notice and falls back to `WARNING`.

## Timeouts and retries

```python
from albert import Albert

client = Albert(timeout=(5, 120), retries=5)
```

- **`timeout`**: how many seconds to wait. Pass one number for both connecting and reading, or a
  `(connect, read)` pair. The default is 10 seconds to connect and 300 seconds to read.
  `timeout=None` waits indefinitely.
- **`retries`**: how many times a failed call is retried (default 3). Rate-limited calls are
  retried for every operation. Temporary platform errors are retried only for calls that give
  the same result when repeated, such as reads, searches and deletes, so a create is never
  applied twice. When the platform asks the SDK to wait before retrying, it waits.

## Extra headers

Pass `headers` to add your own headers to every call:

```python
from albert import Albert

client = Albert(headers={"X-Integration-Name": "nightly-sync"})
```

## Proxies

Proxies are configured in code when you create the client, not through an environment
variable. Proxy settings apply to everything the SDK does, including file uploads.

If your network uses a fixed proxy, pass its URLs keyed by scheme:

```python
from albert import Albert

client = Albert(proxies={"https": "http://proxy.company.com:8080"})
```

If the proxy depends on the destination (for example on networks that use a PAC file), pass a
`proxy_resolver` callable. It receives each destination URL and returns the proxy URL to use,
or `None` for a direct connection:

```python
client = Albert(proxy_resolver=my_resolver)
```

See [Session](core/session.md#per-call-proxy-resolution) for the full reference, including a
PAC example.
