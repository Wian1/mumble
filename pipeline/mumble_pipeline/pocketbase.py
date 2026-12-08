"""Minimal PocketBase REST client for publish (PLAN.md Section 11.6). Standard library only.

Only the `deck` and `item` collections are ever written. Learner collections (`review_log`,
`activity_log`, ...) are not touched: the client has no code path that names them, and
`upload` refuses any other collection.
"""

from __future__ import annotations

import json
import re
import urllib.error
import urllib.parse
import urllib.request
import uuid
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from typing import Any

# The only collections publish may write (Section 11.6: "Never touch review_log").
CONTENT_COLLECTIONS = frozenset({"deck", "item"})
PAGE_SIZE = 500

Transport = Callable[[str, str, dict[str, str], bytes | None], tuple[int, bytes]]


class PocketBaseError(Exception):
    pass


@dataclass(frozen=True)
class FilePart:
    filename: str
    content: bytes
    content_type: str


def urllib_transport(
    method: str, url: str, headers: dict[str, str], body: bytes | None
) -> tuple[int, bytes]:
    request = urllib.request.Request(url, data=body, headers=headers, method=method)
    try:
        with urllib.request.urlopen(request, timeout=60) as response:  # noqa: S310 - our URL
            return response.status, response.read()
    except urllib.error.HTTPError as e:
        return e.code, e.read()


def quote_filter_value(value: str) -> str:
    """A PocketBase filter string literal. Values here are ids we generate; be strict anyway."""
    if not re.fullmatch(r"[A-Za-z0-9_\-]+", value):
        raise PocketBaseError(f"refusing to put {value!r} in a filter")
    return f'"{value}"'


def _multipart(fields: dict[str, Any], files: dict[str, FilePart]) -> tuple[bytes, str]:
    boundary = f"mumble-{uuid.uuid4().hex}"
    out = bytearray()
    for name, value in fields.items():
        if value is None:
            text = ""  # an empty form value is PocketBase's "no value" (number fields: 0)
        elif isinstance(value, str):
            text = value
        else:
            text = json.dumps(value, ensure_ascii=False)
        out += f'--{boundary}\r\nContent-Disposition: form-data; name="{name}"\r\n\r\n'.encode()
        out += text.encode("utf-8") + b"\r\n"
    for name, part in files.items():
        out += (
            f'--{boundary}\r\nContent-Disposition: form-data; name="{name}"; '
            f'filename="{part.filename}"\r\nContent-Type: {part.content_type}\r\n\r\n'
        ).encode()
        out += part.content + b"\r\n"
    out += f"--{boundary}--\r\n".encode()
    return bytes(out), f"multipart/form-data; boundary={boundary}"


class PocketBase:
    def __init__(self, base_url: str, transport: Transport = urllib_transport) -> None:
        self.base_url = base_url.rstrip("/")
        self._transport = transport
        self._token: str | None = None

    def _request(
        self,
        method: str,
        path: str,
        *,
        query: dict[str, str] | None = None,
        json_body: dict[str, Any] | None = None,
        files: dict[str, FilePart] | None = None,
    ) -> dict[str, Any]:
        url = self.base_url + path
        if query:
            url += "?" + urllib.parse.urlencode(query)
        headers: dict[str, str] = {"Accept": "application/json"}
        if self._token:
            headers["Authorization"] = self._token
        body: bytes | None = None
        if files:
            body, headers["Content-Type"] = _multipart(json_body or {}, files)
        elif json_body is not None:
            body = json.dumps(json_body, ensure_ascii=False).encode("utf-8")
            headers["Content-Type"] = "application/json"
        status, raw = self._transport(method, url, headers, body)
        data = json.loads(raw) if raw else {}
        if status >= 400:
            raise PocketBaseError(f"{method} {path}: HTTP {status}: {data.get('message', raw)}")
        return data

    def auth_superuser(self, email: str, password: str) -> None:
        data = self._request(
            "POST",
            "/api/collections/_superusers/auth-with-password",
            json_body={"identity": email, "password": password},
        )
        self._token = data["token"]

    def list_all(self, collection: str, filter_expr: str) -> Iterator[dict[str, Any]]:
        page = 1
        while True:
            data = self._request(
                "GET",
                f"/api/collections/{collection}/records",
                query={
                    "page": str(page),
                    "perPage": str(PAGE_SIZE),
                    "filter": filter_expr,
                    "skipTotal": "1",
                },
            )
            items = data.get("items", [])
            yield from items
            if len(items) < PAGE_SIZE:
                return
            page += 1

    def save(
        self,
        collection: str,
        fields: dict[str, Any],
        *,
        record_id: str | None = None,
        files: dict[str, FilePart] | None = None,
    ) -> dict[str, Any]:
        if collection not in CONTENT_COLLECTIONS:
            raise PocketBaseError(f"publish may only write {sorted(CONTENT_COLLECTIONS)}")
        path = f"/api/collections/{collection}/records"
        if record_id is None:
            return self._request("POST", path, json_body=fields, files=files)
        return self._request("PATCH", f"{path}/{record_id}", json_body=fields, files=files)
