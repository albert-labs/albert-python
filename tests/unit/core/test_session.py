"""Tests for ``AlbertSession``: URL joining, query encoding, timeout, auth, retries.

These exercise the real ``requests.Session`` request path with ``responses`` faking
the transport, so behavior (headers sent, URL built, exceptions raised) is verified
against what actually goes over the wire rather than against a hand-rolled stub.
"""

import pytest
import requests
import responses

from albert.core.session import (
    DEFAULT_TIMEOUT,
    RETRYABLE_STATUSES,
    AlbertSession,
    _retry_safe_request,
)
from albert.core.shared.enums import OrderBy
from albert.exceptions import (
    AlbertClientError,
    AlbertServerError,
    BadGateway,
    BadRequestError,
    ForbiddenError,
    InternalServerError,
    NotFoundError,
    UnauthorizedError,
)
from tests.unit.conftest import UNIT_BASE_URL


class _FakeAuthManager:
    """Minimal duck-typed auth manager exposing only what AlbertSession needs."""

    def __init__(self, token: str) -> None:
        self._token = token
        self.calls = 0

    def get_access_token(self) -> str:
        self.calls += 1
        return self._token


# --- construction -----------------------------------------------------------


def test_requires_token_or_auth_manager():
    """Test that omitting both token and auth_manager raises ValueError."""
    with pytest.raises(ValueError):
        AlbertSession(base_url=UNIT_BASE_URL)


def test_static_token_used_when_no_auth_manager():
    """Test that the access token comes from the static token by default."""
    session = AlbertSession(base_url=UNIT_BASE_URL, token="static-token")

    assert session._access_token == "static-token"


def test_auth_manager_overrides_static_token():
    """Test that an auth_manager takes priority over a provided static token."""
    manager = _FakeAuthManager("manager-token")
    session = AlbertSession(base_url=UNIT_BASE_URL, token="static-token", auth_manager=manager)

    assert session._access_token == "manager-token"
    assert manager.calls == 1


# --- URL joining -------------------------------------------------------------


@responses.activate
def test_relative_path_is_joined_with_base_url():
    """Test that a relative path is appended to the session's base_url."""
    session = AlbertSession(base_url=UNIT_BASE_URL, token="t")
    responses.get(f"{UNIT_BASE_URL}/api/v3/x/1", json={})

    session.get("/api/v3/x/1")

    assert responses.calls[0].request.url == f"{UNIT_BASE_URL}/api/v3/x/1"


@responses.activate
def test_absolute_url_path_bypasses_base_url():
    """Test that a path already starting with http is used as-is, ignoring base_url."""
    session = AlbertSession(base_url=UNIT_BASE_URL, token="t")
    responses.get("https://other.example/api/v3/x/1", json={})

    session.get("https://other.example/api/v3/x/1")

    assert responses.calls[0].request.url == "https://other.example/api/v3/x/1"


@responses.activate
def test_leading_slash_path_resets_to_base_url_root():
    """Test the urljoin gotcha: a leading-slash path drops any base_url subpath.

    ``urljoin`` treats a path beginning with "/" as rooted at the host, discarding
    whatever path segments the base_url carried.
    """
    session = AlbertSession(base_url=f"{UNIT_BASE_URL}/tenant/sub/", token="t")
    responses.get(f"{UNIT_BASE_URL}/api/v3/x", json={})

    session.get("/api/v3/x")

    assert responses.calls[0].request.url == f"{UNIT_BASE_URL}/api/v3/x"


@responses.activate
def test_base_url_without_trailing_slash_still_joins_relative_path():
    """Test that a base_url with no trailing slash still joins a relative path correctly."""
    session = AlbertSession(base_url=UNIT_BASE_URL, token="t")
    responses.get(f"{UNIT_BASE_URL}/api/v3/x", json={})

    session.get("/api/v3/x")

    assert responses.calls[0].request.url == f"{UNIT_BASE_URL}/api/v3/x"


# --- _encode_query_params ----------------------------------------------------


def test_encode_query_params_converts_bool_to_lowercase_json():
    """Test that booleans are encoded as lowercase JSON literals, not Python str()."""
    session = AlbertSession(base_url=UNIT_BASE_URL, token="t")

    result = session._encode_query_params({"active": True, "archived": False})

    assert result == {"active": "true", "archived": "false"}


def test_encode_query_params_converts_enum_to_value():
    """Test that a bare Enum value is replaced with its underlying value."""
    session = AlbertSession(base_url=UNIT_BASE_URL, token="t")

    result = session._encode_query_params({"order": OrderBy.DESCENDING})

    assert result == {"order": "desc"}


def test_encode_query_params_converts_list_of_enums():
    """Test that a list containing only Enum members is converted element-wise."""
    session = AlbertSession(base_url=UNIT_BASE_URL, token="t")

    result = session._encode_query_params({"orders": [OrderBy.ASCENDING, OrderBy.DESCENDING]})

    assert result == {"orders": ["asc", "desc"]}


def test_encode_query_params_leaves_mixed_list_unconverted():
    """Test that a list mixing Enum and non-Enum items is passed through unchanged.

    The conversion only fires when every item in the list is an Enum member.
    """
    session = AlbertSession(base_url=UNIT_BASE_URL, token="t")

    result = session._encode_query_params({"mixed": [1, OrderBy.ASCENDING]})

    assert result == {"mixed": [1, OrderBy.ASCENDING]}


def test_encode_query_params_drops_none_values():
    """Test that keys whose value is None are dropped entirely, not sent as empty."""
    session = AlbertSession(base_url=UNIT_BASE_URL, token="t")

    result = session._encode_query_params({"keep": "x", "drop": None})

    assert result == {"keep": "x"}


def test_encode_query_params_passes_through_plain_values():
    """Test that ordinary scalar values are returned unchanged."""
    session = AlbertSession(base_url=UNIT_BASE_URL, token="t")

    result = session._encode_query_params({"limit": 25, "text": "water"})

    assert result == {"limit": 25, "text": "water"}


# --- query string on the wire -------------------------------------------------


@responses.activate
def test_query_params_are_quoted_with_space_not_plus():
    """Test that query values use %20 for spaces (quote), not + (quote_plus).

    The SDK encodes manually via ``quote`` because ``requests``' default
    ``quote_plus`` breaks CAS pagination.
    """
    session = AlbertSession(base_url=UNIT_BASE_URL, token="t")
    responses.get(f"{UNIT_BASE_URL}/api/v3/x", json={})

    session.get("/api/v3/x", params={"text": "hello world"})

    assert responses.calls[0].request.url == f"{UNIT_BASE_URL}/api/v3/x?text=hello%20world"


@responses.activate
def test_list_query_param_is_repeated_not_comma_joined():
    """Test that a list-valued query param is sent as repeated key=value pairs."""
    session = AlbertSession(base_url=UNIT_BASE_URL, token="t")
    responses.get(f"{UNIT_BASE_URL}/api/v3/x", json={})

    session.get("/api/v3/x", params={"ids": ["a", "b"]})

    assert responses.calls[0].request.url == f"{UNIT_BASE_URL}/api/v3/x?ids=a&ids=b"


@responses.activate
def test_no_query_string_appended_when_params_empty():
    """Test that an empty or all-None params dict produces a bare URL with no '?'."""
    session = AlbertSession(base_url=UNIT_BASE_URL, token="t")
    responses.get(f"{UNIT_BASE_URL}/api/v3/x", json={})

    session.get("/api/v3/x", params={"drop": None})

    assert responses.calls[0].request.url == f"{UNIT_BASE_URL}/api/v3/x"


# --- Authorization header -----------------------------------------------------


@responses.activate
def test_authorization_header_from_static_token():
    """Test that the Authorization header carries the static bearer token."""
    session = AlbertSession(base_url=UNIT_BASE_URL, token="abc123")
    responses.get(f"{UNIT_BASE_URL}/api/v3/x", json={})

    session.get("/api/v3/x")

    assert responses.calls[0].request.headers["Authorization"] == "Bearer abc123"


@responses.activate
def test_authorization_header_from_auth_manager():
    """Test that the Authorization header is refreshed from the auth manager each call."""
    manager = _FakeAuthManager("manager-token")
    session = AlbertSession(base_url=UNIT_BASE_URL, auth_manager=manager)
    responses.get(f"{UNIT_BASE_URL}/api/v3/x", json={})

    session.get("/api/v3/x")

    assert responses.calls[0].request.headers["Authorization"] == "Bearer manager-token"


@responses.activate
def test_caller_supplied_authorization_header_cannot_override():
    """Test that a caller-passed Authorization header is replaced, not merged or kept."""
    session = AlbertSession(base_url=UNIT_BASE_URL, token="real-token")
    responses.get(f"{UNIT_BASE_URL}/api/v3/x", json={})

    session.get("/api/v3/x", headers={"Authorization": "Bearer spoofed"})

    assert responses.calls[0].request.headers["Authorization"] == "Bearer real-token"


# --- timeout passthrough -------------------------------------------------------


def test_default_timeout_applied_when_not_configured(monkeypatch: pytest.MonkeyPatch):
    """Test that the session default timeout applies when no timeout is configured."""
    captured = {}

    def fake_send(self, request, **kwargs):
        captured.update(kwargs)
        resp = requests.Response()
        resp.status_code = 200
        resp.request = request
        resp._content = b"{}"
        return resp

    monkeypatch.setattr(requests.Session, "send", fake_send)
    session = AlbertSession(base_url=UNIT_BASE_URL, token="t")

    session.get("/api/v3/x")

    assert captured["timeout"] == DEFAULT_TIMEOUT


def test_timeout_none_disables_timeout(monkeypatch: pytest.MonkeyPatch):
    """Test that passing timeout=None explicitly leaves calls without a timeout."""
    captured = {}

    def fake_send(self, request, **kwargs):
        captured.update(kwargs)
        resp = requests.Response()
        resp.status_code = 200
        resp.request = request
        resp._content = b"{}"
        return resp

    monkeypatch.setattr(requests.Session, "send", fake_send)
    session = AlbertSession(base_url=UNIT_BASE_URL, token="t", timeout=None)

    session.get("/api/v3/x")

    assert captured["timeout"] is None


def test_session_timeout_applied_by_default(monkeypatch: pytest.MonkeyPatch):
    """Test that a session-level timeout is used when a call doesn't pass its own."""
    captured = {}

    def fake_send(self, request, **kwargs):
        captured.update(kwargs)
        resp = requests.Response()
        resp.status_code = 200
        resp.request = request
        resp._content = b"{}"
        return resp

    monkeypatch.setattr(requests.Session, "send", fake_send)
    session = AlbertSession(base_url=UNIT_BASE_URL, token="t", timeout=7.5)

    session.get("/api/v3/x")

    assert captured["timeout"] == 7.5


def test_per_call_timeout_overrides_session_default(monkeypatch: pytest.MonkeyPatch):
    """Test that a per-call timeout takes precedence over the session default."""
    captured = {}

    def fake_send(self, request, **kwargs):
        captured.update(kwargs)
        resp = requests.Response()
        resp.status_code = 200
        resp.request = request
        resp._content = b"{}"
        return resp

    monkeypatch.setattr(requests.Session, "send", fake_send)
    session = AlbertSession(base_url=UNIT_BASE_URL, token="t", timeout=7.5)

    session.get("/api/v3/x", timeout=2)

    assert captured["timeout"] == 2


# --- status code -> exception mapping -----------------------------------------


@pytest.mark.parametrize(
    "status,exc_cls",
    [
        (400, BadRequestError),
        (401, UnauthorizedError),
        (403, ForbiddenError),
        (404, NotFoundError),
        (409, AlbertClientError),
        (500, InternalServerError),
        (502, BadGateway),
        (503, AlbertServerError),
    ],
)
@responses.activate
def test_status_code_maps_to_expected_exception(status, exc_cls):
    """Test that each HTTP error status raises the corresponding SDK exception class."""
    session = AlbertSession(base_url=UNIT_BASE_URL, token="t")
    responses.get(f"{UNIT_BASE_URL}/api/v3/x", status=status, json={"errors": "boom"})

    with pytest.raises(exc_cls):
        session.get("/api/v3/x")


@responses.activate
def test_successful_response_is_returned_without_raising():
    """Test that a 2xx response is returned normally, with no exception raised."""
    session = AlbertSession(base_url=UNIT_BASE_URL, token="t")
    responses.get(f"{UNIT_BASE_URL}/api/v3/x", status=200, json={"ok": True})

    response = session.get("/api/v3/x")

    assert response.json() == {"ok": True}


# --- uploads to pre-signed storage URLs ---------------------------------------


@responses.activate
def test_upload_to_signed_url_sends_no_authorization_header():
    """Test that storage uploads never carry the session's Albert credentials."""
    session = AlbertSession(
        base_url=UNIT_BASE_URL, token="abc123", headers={"Authorization": "Bearer from-headers"}
    )
    responses.put("https://storage.example/signed-upload", status=200)

    session.upload_to_signed_url(
        url="https://storage.example/signed-upload", data=b"contents", content_type="text/csv"
    )

    request = responses.calls[0].request
    assert "Authorization" not in request.headers
    assert request.headers["Content-Type"] == "text/csv"
    assert request.body == b"contents"


@responses.activate
def test_upload_to_signed_url_error_excludes_signed_query_and_body():
    """Test that a rejected upload's error omits the URL credentials and file contents."""
    session = AlbertSession(base_url=UNIT_BASE_URL, token="t")
    responses.put("https://storage.example/signed-upload", status=400)

    with pytest.raises(BadRequestError) as excinfo:
        session.upload_to_signed_url(
            url="https://storage.example/signed-upload?X-Amz-Signature=secret-credential",
            data=b"secret file contents",
            content_type="text/csv",
        )

    message = str(excinfo.value)
    assert "secret-credential" not in message
    assert "secret file contents" not in message
    assert "https://storage.example/signed-upload" in message


def test_upload_to_signed_url_applies_session_timeout(monkeypatch: pytest.MonkeyPatch):
    """Test that storage uploads use the session default timeout, not no timeout."""
    captured = {}

    def fake_send(self, request, **kwargs):
        captured.update(kwargs)
        resp = requests.Response()
        resp.status_code = 200
        resp.request = request
        resp._content = b""
        return resp

    monkeypatch.setattr(requests.Session, "send", fake_send)
    session = AlbertSession(base_url=UNIT_BASE_URL, token="t")

    session.upload_to_signed_url(
        url="https://storage.example/signed-upload", data=b"x", content_type="text/csv"
    )

    assert captured["timeout"] == DEFAULT_TIMEOUT


@responses.activate
def test_upload_to_signed_url_raises_on_error_status():
    """Test that a rejected storage upload raises instead of passing silently."""
    session = AlbertSession(base_url=UNIT_BASE_URL, token="t")
    responses.put("https://storage.example/signed-upload", status=403)

    with pytest.raises(ForbiddenError):
        session.upload_to_signed_url(
            url="https://storage.example/signed-upload", data=b"x", content_type="text/csv"
        )


def test_upload_to_signed_url_dispatches_through_mounted_adapter(monkeypatch: pytest.MonkeyPatch):
    """Test that the upload helper dispatches through the session's mounted adapter."""
    seen = {}

    def fake_send(self, request, **kwargs):
        seen["adapter"] = self
        resp = requests.Response()
        resp.status_code = 200
        resp.request = request
        resp._content = b""
        return resp

    monkeypatch.setattr("requests.adapters.HTTPAdapter.send", fake_send)
    session = AlbertSession(base_url=UNIT_BASE_URL, token="t")

    session.upload_to_signed_url(
        url="https://storage.example/signed-upload", data=b"x", content_type="text/csv"
    )

    assert seen["adapter"] is session.get_adapter("https://storage.example")
    assert seen["adapter"].max_retries.total == 3


class _FakeUploadResponse:
    """Minimal urllib3-level response for exercising the real retry machinery offline."""

    status = 200
    version = 11
    reason = "OK"
    headers = {}
    msg = {}
    decode_content = False

    def get_redirect_location(self):
        return False

    def getheader(self, name, default=None):
        return default

    def stream(self, chunk_size, decode_content=True):
        return iter([b""])

    def read(self, *args, **kwargs):
        return b""

    def drain_conn(self):
        pass

    def release_conn(self):
        pass

    def close(self):
        pass


def test_upload_to_signed_url_retries_transient_connection_failures(
    monkeypatch: pytest.MonkeyPatch,
):
    """Test that a dropped connection mid-upload is retried by the session policy."""
    import http.client

    from urllib3.connectionpool import HTTPConnectionPool

    attempts = {"count": 0}

    def fail_twice_then_succeed(self, conn, method, url, **kwargs):
        attempts["count"] += 1
        if attempts["count"] < 3:
            raise http.client.RemoteDisconnected("Remote end closed connection without response")
        return _FakeUploadResponse()

    monkeypatch.setattr(HTTPConnectionPool, "_make_request", fail_twice_then_succeed)
    session = AlbertSession(base_url=UNIT_BASE_URL, token="t")

    session.upload_to_signed_url(
        url="https://storage.example/signed-upload", data=b"x", content_type="text/csv"
    )

    assert attempts["count"] == 3


def test_upload_to_signed_url_connection_failure_omits_signed_query(
    monkeypatch: pytest.MonkeyPatch,
):
    """Test that an exhausted connection failure leaks neither the signed query nor its traceback."""
    import http.client
    import traceback

    from urllib3.connectionpool import HTTPConnectionPool

    def always_fail(self, conn, method, url, **kwargs):
        raise http.client.RemoteDisconnected("Remote end closed connection without response")

    monkeypatch.setattr(HTTPConnectionPool, "_make_request", always_fail)
    session = AlbertSession(base_url=UNIT_BASE_URL, token="t")
    # Kept out of the call statement: Python 3.13+ tracebacks render the full
    # span of a multi-line call, so an inline literal would appear in the test's
    # own frame regardless of what the SDK raises.
    signed_url = "https://storage.example/signed-upload?X-Amz-Signature=secret-credential"

    with pytest.raises(requests.ConnectionError) as excinfo:
        session.upload_to_signed_url(url=signed_url, data=b"x", content_type="text/csv")

    assert "secret-credential" not in str(excinfo.value)
    assert "secret-credential" not in "".join(traceback.format_exception(excinfo.value))
    assert "https://storage.example/signed-upload" in str(excinfo.value)


# --- proxy configuration -------------------------------------------------------


def test_proxies_param_configures_static_proxies():
    """Test that static proxy URLs are applied to the session."""
    session = AlbertSession(
        base_url=UNIT_BASE_URL, token="t", proxies={"https": "http://proxy.corp:8080"}
    )

    assert session.proxies["https"] == "http://proxy.corp:8080"


def _host_routing_resolver(url: str) -> str | None:
    """Test resolver: one host goes through a proxy, everything else is direct."""
    return "http://proxy.corp:8080" if "proxied.example" in url else None


def _capture_send(monkeypatch: pytest.MonkeyPatch, *, content: bytes = b"{}") -> dict:
    captured = {}

    def fake_send(self, request, **kwargs):
        captured.update(kwargs)
        resp = requests.Response()
        resp.status_code = 200
        resp.request = request
        resp._content = content
        return resp

    monkeypatch.setattr(requests.Session, "send", fake_send)
    return captured


def test_proxy_resolver_routes_matching_host_through_proxy(monkeypatch: pytest.MonkeyPatch):
    """Test that a call goes through the proxy the resolver returns for its URL."""
    captured = _capture_send(monkeypatch)
    session = AlbertSession(
        base_url=UNIT_BASE_URL, token="t", proxy_resolver=_host_routing_resolver
    )

    session.get("https://proxied.example/api/v3/x")

    assert captured["proxies"] == {
        "http": "http://proxy.corp:8080",
        "https": "http://proxy.corp:8080",
    }


def test_proxy_resolver_receives_full_url_with_query(monkeypatch: pytest.MonkeyPatch):
    """Test that the resolver is called with the complete destination URL."""
    seen = []
    captured = _capture_send(monkeypatch)
    session = AlbertSession(base_url=UNIT_BASE_URL, token="t", proxy_resolver=seen.append)

    session.get("/api/v3/x", params={"text": "hello world"})

    assert seen == [f"{UNIT_BASE_URL}/api/v3/x?text=hello%20world"]
    assert not captured["proxies"]


def test_proxy_resolver_direct_decision_uses_no_proxy(monkeypatch: pytest.MonkeyPatch):
    """Test that a resolver returning None results in a call with no proxy configured."""
    captured = _capture_send(monkeypatch)
    session = AlbertSession(
        base_url=UNIT_BASE_URL, token="t", proxy_resolver=_host_routing_resolver
    )

    session.get("/api/v3/x")

    assert not captured["proxies"]


def test_proxy_resolver_applies_to_signed_url_uploads(monkeypatch: pytest.MonkeyPatch):
    """Test that storage uploads honor the resolver's decision for the upload URL."""
    captured = _capture_send(monkeypatch)
    session = AlbertSession(
        base_url=UNIT_BASE_URL, token="t", proxy_resolver=_host_routing_resolver
    )

    session.upload_to_signed_url(
        url="https://proxied.example/signed-upload", data=b"x", content_type="text/csv"
    )

    assert captured["proxies"] == {
        "http": "http://proxy.corp:8080",
        "https": "http://proxy.corp:8080",
    }


def test_proxy_resolver_direct_decision_bypasses_environment_proxies(
    monkeypatch: pytest.MonkeyPatch,
):
    """Test that a direct decision ignores proxy settings inherited from the environment."""
    monkeypatch.setenv("HTTP_PROXY", "http://env-proxy:3128")
    monkeypatch.setenv("HTTPS_PROXY", "http://env-proxy:3128")
    monkeypatch.setenv("ALL_PROXY", "http://env-all:3128")
    captured = _capture_send(monkeypatch)
    session = AlbertSession(
        base_url=UNIT_BASE_URL, token="t", proxy_resolver=_host_routing_resolver
    )

    session.get("/api/v3/x")

    assert not captured["proxies"]


def test_proxy_resolver_direct_decision_bypasses_static_proxies(
    monkeypatch: pytest.MonkeyPatch,
):
    """Test that a direct decision ignores the session's static proxies."""
    captured = _capture_send(monkeypatch)
    session = AlbertSession(
        base_url=UNIT_BASE_URL,
        token="t",
        proxy_resolver=_host_routing_resolver,
        proxies={"https": "http://static:9999", "all": "http://static-all:9999"},
    )

    session.get("/api/v3/x")

    assert not captured["proxies"]


def test_proxy_resolver_proxy_decision_overrides_environment_and_static_proxies(
    monkeypatch: pytest.MonkeyPatch,
):
    """Test that a resolved proxy wins over environment and static session proxies."""
    from requests.utils import select_proxy

    monkeypatch.setenv("HTTPS_PROXY", "http://env-proxy:3128")
    monkeypatch.setenv("ALL_PROXY", "http://env-all:3128")
    captured = _capture_send(monkeypatch)
    session = AlbertSession(
        base_url=UNIT_BASE_URL,
        token="t",
        proxy_resolver=_host_routing_resolver,
        proxies={"https": "http://static:9999", "all": "http://static-all:9999"},
    )

    session.get("https://proxied.example/api/v3/x")

    assert (
        select_proxy("https://proxied.example/api/v3/x", captured["proxies"])
        == "http://proxy.corp:8080"
    )


def test_download_from_signed_url_uses_static_proxies(monkeypatch: pytest.MonkeyPatch):
    """Test that signed downloads use the session's static proxy configuration."""
    from requests.utils import select_proxy

    captured = _capture_send(monkeypatch)
    session = AlbertSession(
        base_url=UNIT_BASE_URL, token="t", proxies={"https": "http://static:9999"}
    )
    url = "https://files.example/signed-download"

    session.download_from_signed_url(url=url, timeout=120)

    assert select_proxy(url, captured["proxies"]) == "http://static:9999"


def test_download_from_signed_url_uses_proxy_resolver(monkeypatch: pytest.MonkeyPatch):
    """Test that signed downloads use the resolver's proxy decision for their full URL."""
    seen = []

    def resolver(url: str) -> str:
        seen.append(url)
        return "http://proxy.corp:8080"

    captured = _capture_send(monkeypatch)
    session = AlbertSession(base_url=UNIT_BASE_URL, token="t", proxy_resolver=resolver)
    url = "https://files.example/signed-download?signature=abc"

    session.download_from_signed_url(url=url, timeout=120)

    assert seen == [url]
    assert captured["proxies"] == {
        "http": "http://proxy.corp:8080",
        "https": "http://proxy.corp:8080",
    }


def test_download_from_signed_url_direct_decision_bypasses_other_proxies(
    monkeypatch: pytest.MonkeyPatch,
):
    """Test that a direct download decision bypasses static and environment proxies."""
    monkeypatch.setenv("HTTPS_PROXY", "http://env-proxy:3128")
    monkeypatch.setenv("ALL_PROXY", "http://env-all:3128")
    captured = _capture_send(monkeypatch)
    session = AlbertSession(
        base_url=UNIT_BASE_URL,
        token="t",
        proxies={"https": "http://static:9999"},
        proxy_resolver=lambda url: None,
    )

    session.download_from_signed_url(url="https://files.example/signed-download", timeout=120)

    assert not captured["proxies"]


def test_download_from_signed_url_uses_caller_timeout(monkeypatch: pytest.MonkeyPatch):
    """Test that signed downloads retain the caller's timeout."""
    captured = _capture_send(monkeypatch)
    session = AlbertSession(base_url=UNIT_BASE_URL, token="t")

    session.download_from_signed_url(url="https://files.example/signed-download", timeout=120)

    assert captured["timeout"] == 120


def test_proxies_with_proxy_resolver_warns_that_static_are_ignored(
    caplog: pytest.LogCaptureFixture,
):
    """Test that combining static proxies with a resolver logs that the resolver wins."""
    with caplog.at_level("WARNING"):
        AlbertSession(
            base_url=UNIT_BASE_URL,
            token="t",
            proxies={"https": "http://static:9999"},
            proxy_resolver=_host_routing_resolver,
        )

    assert any("static proxies are ignored" in record.message for record in caplog.records)


def test_client_entry_points_forward_proxy_configuration(monkeypatch: pytest.MonkeyPatch):
    """Test that the client helpers hand proxy configuration to the session and login."""
    from albert import Albert
    from albert.core.auth.sso import AlbertSSOClient

    monkeypatch.setattr(AlbertSSOClient, "authenticate", lambda self, **kwargs: None)

    static = {"https": "http://proxy.corp:8080"}
    clients = [
        Albert.from_token(
            base_url=UNIT_BASE_URL,
            token="t",
            proxies=static,
            proxy_resolver=_host_routing_resolver,
        ),
        Albert.from_client_credentials(
            base_url=UNIT_BASE_URL,
            client_id="i",
            client_secret="s",
            proxies=static,
            proxy_resolver=_host_routing_resolver,
        ),
        Albert.from_sso(
            base_url=UNIT_BASE_URL,
            email="u@example.com",
            proxies=static,
            proxy_resolver=_host_routing_resolver,
        ),
    ]

    for client in clients:
        assert client.session.proxies["https"] == "http://proxy.corp:8080"
        assert client.session._proxy_resolver is _host_routing_resolver
        auth_manager = client.session._auth_manager
        if auth_manager is not None:
            assert auth_manager.proxies == static
            assert auth_manager.proxy_resolver is _host_routing_resolver


def _make_auth_manager(**overrides):
    from pydantic import SecretStr

    from albert.core.auth.credentials import AlbertClientCredentials

    options = {
        "id": "client-id",
        "secret": SecretStr("client-secret"),
        "base_url": UNIT_BASE_URL,
    }
    options.update(overrides)
    return AlbertClientCredentials(**options)


def _session_with_auth_manager(manager, **proxy_options):
    return AlbertSession(base_url=UNIT_BASE_URL, auth_manager=manager, **proxy_options)


def _client_session_with_auth_manager(manager, **proxy_options):
    from albert import Albert

    return Albert(auth_manager=manager, **proxy_options).session


def _capture_token_send(monkeypatch: pytest.MonkeyPatch) -> dict:
    return _capture_send(
        monkeypatch,
        content=b'{"access_token": "tok1", "refresh_token": "r1", "expires_in": 3600}',
    )


@pytest.mark.parametrize(
    "build_session",
    [_session_with_auth_manager, _client_session_with_auth_manager],
    ids=["direct-session", "client"],
)
def test_supplied_auth_manager_uses_outer_static_proxies(
    monkeypatch: pytest.MonkeyPatch, build_session
):
    """Test that outer static proxies apply to token acquisition with a supplied manager."""
    manager = _make_auth_manager()
    captured = _capture_token_send(monkeypatch)
    static = {"https": "http://outer-proxy:8080"}
    session = build_session(manager, proxies=static)

    assert session._access_token == "tok1"
    assert captured["proxies"] == static


@pytest.mark.parametrize(
    "build_session",
    [_session_with_auth_manager, _client_session_with_auth_manager],
    ids=["direct-session", "client"],
)
def test_supplied_auth_manager_uses_outer_proxy_resolver(
    monkeypatch: pytest.MonkeyPatch, build_session
):
    """Test that the outer resolver applies to token acquisition with a supplied manager."""
    seen = []

    def resolver(url: str) -> str:
        seen.append(url)
        return "http://outer-proxy:8080"

    manager = _make_auth_manager()
    captured = _capture_token_send(monkeypatch)
    session = build_session(manager, proxy_resolver=resolver)

    assert session._access_token == "tok1"
    assert seen == [manager.oauth_token_url]
    assert captured["proxies"] == {
        "http": "http://outer-proxy:8080",
        "https": "http://outer-proxy:8080",
    }


def test_outer_static_proxies_replace_supplied_manager_resolver(
    monkeypatch: pytest.MonkeyPatch,
):
    """Test that outer static proxies replace the supplied manager's proxy configuration."""
    manager = _make_auth_manager(
        proxies={"https": "http://manager-proxy:8080"},
        proxy_resolver=_host_routing_resolver,
    )
    captured = _capture_token_send(monkeypatch)
    static = {"https": "http://outer-proxy:8080"}
    session = AlbertSession(base_url=UNIT_BASE_URL, auth_manager=manager, proxies=static)

    assert session._access_token == "tok1"
    assert captured["proxies"] == static


def test_outer_proxy_resolver_replaces_supplied_manager_static_proxies(
    monkeypatch: pytest.MonkeyPatch,
):
    """Test that an outer resolver replaces the supplied manager's static proxies."""
    manager = _make_auth_manager(proxies={"https": "http://manager-proxy:8080"})
    captured = _capture_token_send(monkeypatch)
    session = AlbertSession(
        base_url=UNIT_BASE_URL,
        auth_manager=manager,
        proxy_resolver=_host_routing_resolver,
    )

    assert session._access_token == "tok1"
    assert not captured["proxies"]


def test_supplied_auth_manager_retains_proxies_without_outer_configuration(
    monkeypatch: pytest.MonkeyPatch,
):
    """Test that omitted outer proxy options preserve the supplied manager's configuration."""
    static = {"https": "http://manager-proxy:8080"}
    manager = _make_auth_manager(proxies=static)
    captured = _capture_token_send(monkeypatch)
    session = AlbertSession(base_url=UNIT_BASE_URL, auth_manager=manager)

    assert session._access_token == "tok1"
    assert captured["proxies"] == static


# --- retry configuration on the mounted adapter -------------------------------


def test_default_retry_configuration_on_adapter():
    """Test the urllib3 Retry object mounted by default (3 retries, backoff, forcelist)."""
    session = AlbertSession(base_url=UNIT_BASE_URL, token="t")

    retry = session.get_adapter(UNIT_BASE_URL).max_retries

    assert retry.total == 3
    assert retry.read == 3
    assert retry.connect == 3
    assert retry.backoff_factor == 0.3
    assert retry.status_forcelist == RETRYABLE_STATUSES
    assert retry.raise_on_status is False


@pytest.mark.parametrize(
    "method,status_code,expected",
    [
        ("GET", 429, True),
        ("POST", 429, True),
        ("PATCH", 429, True),
        ("DELETE", 429, True),
        ("GET", 500, True),
        ("PUT", 503, True),
        ("POST", 500, False),
        ("PATCH", 503, False),
        ("POST", 400, False),
        ("GET", 400, False),
    ],
)
def test_throttled_calls_are_retried_for_every_method(
    method: str, status_code: int, expected: bool
):
    """Test that 429 is retryable for all methods while 5xx stays idempotent-only."""
    session = AlbertSession(base_url=UNIT_BASE_URL, token="t")
    retry = session.get_adapter(UNIT_BASE_URL).max_retries

    assert retry.is_retry(method, status_code) is expected


@pytest.mark.parametrize(
    "method,status_code,expected",
    [
        ("POST", 403, True),
        ("POST", 500, True),
        ("PATCH", 502, True),
        ("POST", 503, True),
        ("PATCH", 504, True),
        ("POST", 400, False),
        ("POST", 404, False),
    ],
)
def test_retry_safe_calls_are_retried_on_forcelist_statuses_for_any_method(
    method: str, status_code: int, expected: bool
):
    """Test that retry-safe calls retry every forcelist status for any method."""
    session = AlbertSession(base_url=UNIT_BASE_URL, token="t")
    retry = session.get_adapter(UNIT_BASE_URL).max_retries

    marker = _retry_safe_request.set(True)
    try:
        assert retry.is_retry(method, status_code) is expected
    finally:
        _retry_safe_request.reset(marker)


def test_retry_safe_marker_set_only_during_marked_request(monkeypatch: pytest.MonkeyPatch):
    """Test that retry_safe=True marks the call as retry-safe only for its duration."""
    observed = []

    def fake_send(self, request, **kwargs):
        observed.append(_retry_safe_request.get(False))
        resp = requests.Response()
        resp.status_code = 200
        resp.request = request
        resp._content = b"{}"
        return resp

    monkeypatch.setattr(requests.Session, "send", fake_send)
    session = AlbertSession(base_url=UNIT_BASE_URL, token="t")

    session.post("/api/v3/x/search", retry_safe=True)
    session.post("/api/v3/x")

    assert observed == [True, False]
    assert _retry_safe_request.get(False) is False


def test_custom_retries_configures_adapter():
    """Test that a custom retries count is applied to both mounted adapters."""
    session = AlbertSession(base_url=UNIT_BASE_URL, token="t", retries=5)

    http_retry = session.get_adapter("http://unit.test").max_retries
    https_retry = session.get_adapter("https://unit.test").max_retries

    assert http_retry.total == 5
    assert https_retry.total == 5


def test_zero_retries_is_respected_not_treated_as_falsy_default():
    """Test that retries=0 disables retries instead of falling back to the default of 3.

    The fallback is gated on ``is not None``, not on truthiness, so 0 must stick.
    """
    session = AlbertSession(base_url=UNIT_BASE_URL, token="t", retries=0)

    retry = session.get_adapter(UNIT_BASE_URL).max_retries

    assert retry.total == 0


# --- extra headers --------------------------------------------------------------


def test_extra_headers_do_not_replace_authorization_slot():
    """Test that extra constructor headers merge over defaults but never set auth.

    Authorization is applied per-request from credentials, so it is absent from
    the session's static header dict even when other headers are supplied.
    """
    session = AlbertSession(base_url=UNIT_BASE_URL, token="t", headers={"X-Custom": "value"})

    assert session.headers["X-Custom"] == "value"
    assert "Authorization" not in session.headers
