"""Checks that every method with a path parameter keeps the value inside its own URL segment."""

from __future__ import annotations

import re
from typing import Any, List, Tuple, Callable, cast
from pathlib import Path

import httpx
import pytest

import arcadepy.resources
from arcadepy import Arcade, AsyncArcade

base_url = "https://api.example.invalid"

# (method, HTTP method, path with `{}` in place of the parameter)
CASES = [
    ("admin.auth_providers.delete", "DELETE", "/v1/admin/auth_providers/{}"),
    ("admin.auth_providers.get", "GET", "/v1/admin/auth_providers/{}"),
    ("admin.auth_providers.patch", "PATCH", "/v1/admin/auth_providers/{}"),
    ("admin.secrets.delete", "DELETE", "/v1/admin/secrets/{}"),
    ("admin.user_connections.delete", "DELETE", "/v1/admin/user_connections/{}"),
    ("tools.get", "GET", "/v1/tools/{}"),
    ("tools.formatted.get", "GET", "/v1/formatted_tools/{}"),
    ("tools.scheduled.get", "GET", "/v1/scheduled_tools/{}"),
    ("workers.update", "PATCH", "/v1/workers/{}"),
    ("workers.delete", "DELETE", "/v1/workers/{}"),
    ("workers.get", "GET", "/v1/workers/{}"),
    ("workers.health", "GET", "/v1/workers/{}/health"),
    ("workers.tools", "GET", "/v1/workers/{}/tools"),
]

VALUES = [
    ("Github.SetStarred@1.0.0", "Github.SetStarred@1.0.0"),  # ordinary values are unchanged
    ("a/b", "a%2Fb"),
    ("../other", "..%2Fother"),
    ("x?key=value", "x%3Fkey=value"),
    ("x#y", "x%23y"),
    ("%2e%2e", "%252e%252e"),
]

all_cases = pytest.mark.parametrize("method, http_method, path", CASES, ids=[case[0] for case in CASES])
all_values = pytest.mark.parametrize("value, encoded", VALUES)


def resolve(client: object, method: str) -> Callable[..., Any]:
    target: Any = client
    for name in method.split("."):
        target = getattr(target, name)
    return cast("Callable[..., Any]", target)


class Recorder:
    """Stands in for the network and records the requests that would have been sent."""

    def __init__(self) -> None:
        self.sent: List[Tuple[str, str]] = []
        self.transport = httpx.MockTransport(self._handle)

    def _handle(self, request: httpx.Request) -> httpx.Response:
        self.sent.append((request.method, request.url.raw_path.decode()))
        return httpx.Response(200, json={})


@all_cases
@all_values
def test_value_stays_in_its_segment(method: str, http_method: str, path: str, value: str, encoded: str) -> None:
    recorder = Recorder()
    http_client = httpx.Client(transport=recorder.transport)
    with Arcade(base_url=base_url, api_key="key", http_client=http_client) as client:
        resolve(client, method)(value)
    assert recorder.sent == [(http_method, path.format(encoded))]


@all_cases
@all_values
async def test_value_stays_in_its_segment_async(
    method: str, http_method: str, path: str, value: str, encoded: str
) -> None:
    recorder = Recorder()
    http_client = httpx.AsyncClient(transport=recorder.transport)
    async with AsyncArcade(base_url=base_url, api_key="key", http_client=http_client) as client:
        await resolve(client, method)(value)
    assert recorder.sent == [(http_method, path.format(encoded))]


@pytest.mark.parametrize("method", [case[0] for case in CASES])
@pytest.mark.parametrize("value", [".", ".."])
def test_dot_segment_is_rejected(method: str, value: str) -> None:
    recorder = Recorder()
    http_client = httpx.Client(transport=recorder.transport)
    with Arcade(base_url=base_url, api_key="key", http_client=http_client) as client:
        with pytest.raises(ValueError, match="dot-segment"):
            resolve(client, method)(value)
    assert recorder.sent == []


def test_no_raw_path_interpolation() -> None:
    """Endpoints must build their path with `path_template`, not an f-string."""
    root = Path(arcadepy.resources.__file__).parent
    offenders = [str(file) for file in root.rglob("*.py") if re.search(r"""\bf["']/""", file.read_text())]
    assert offenders == []
