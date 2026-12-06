"""HTTP transport for internal stack APIs."""
from __future__ import annotations

import http.cookiejar
import json
import urllib.error
import urllib.parse
import urllib.request
from typing import Any


class ApiError(RuntimeError):
    def __init__(self, message: str, status: int | None = None):
        super().__init__(message)
        self.status = status


class Api:
    def __init__(self, base: str, cookie_jar: http.cookiejar.CookieJar | None = None):
        self.base = base.rstrip("/")
        # All endpoints are internal Docker services; never inherit host proxies.
        handlers: list[Any] = [urllib.request.ProxyHandler({})]
        if cookie_jar is not None:
            handlers.append(urllib.request.HTTPCookieProcessor(cookie_jar))
        self.opener = urllib.request.build_opener(*handlers)

    def request(
        self,
        path: str,
        method: str = "GET",
        data: Any | None = None,
        headers: dict[str, str] | None = None,
        params: list[tuple[str, str]] | None = None,
        form: bool = False,
    ) -> Any:
        url = self.base + path
        if params:
            url += ("&" if "?" in url else "?") + urllib.parse.urlencode(params)
        request_headers = {"Accept": "application/json"}
        request_headers.update(headers or {})
        payload = None
        if data is not None:
            if form:
                payload = urllib.parse.urlencode(data).encode("utf-8")
                request_headers.setdefault("Content-Type", "application/x-www-form-urlencoded")
            else:
                payload = json.dumps(data).encode("utf-8")
                request_headers.setdefault("Content-Type", "application/json")
        request = urllib.request.Request(
            url, data=payload, headers=request_headers, method=method
        )
        try:
            with self.opener.open(request, timeout=15) as response:
                raw = response.read()
                if not raw:
                    return None
                content_type = response.headers.get("Content-Type", "")
                if "json" in content_type.lower() or raw.lstrip()[:1] in (b"{", b"["):
                    try:
                        return json.loads(raw.decode("utf-8"))
                    except (ValueError, UnicodeError):
                        raise ApiError(f"{method} {path} returned invalid JSON") from None
                return raw.decode("utf-8", errors="replace")
        except urllib.error.HTTPError as error:
            # Do not echo response bodies: upstream errors can contain API keys or credentials.
            error.close()
            raise ApiError(f"{method} {path} returned HTTP {error.code}", status=error.code) from None
        except (urllib.error.URLError, TimeoutError, ConnectionError) as error:
            raise ApiError(f"{method} {path} could not connect: {error}") from None

    def form(self, path, data, headers=None):
        return self.request(path, "POST", data, headers, form=True)


def arr_request(api: Api, path: str, method: str = "GET", data: Any | None = None):
    return api.request(path, method, data, getattr(api, "headers", {}))


