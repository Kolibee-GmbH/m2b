"""A stand-in for a Bitbucket Data Center: a server on this machine that answers the dashboard's list.

It answers ``GET /rest/api/latest/dashboard/pull-requests`` with a page as Atlassian documents it for
Bitbucket Data Center 9.4 (``isLastPage``, ``limit``, ``size``, ``start``, ``values``), the pull
requests under ``role=REVIEWER`` from ``review_requested`` and the others from ``authored``, to a
request that carries its token as ``Authorization: Bearer``; any other token gets 401, as the server
gives it. ``status`` makes it answer that status instead, a redirect with a ``Location`` on itself,
and ``raw`` is sent in place of the page. Every request is kept in ``asked``, with its token.
"""

from __future__ import annotations

import json
import threading
import urllib.parse
from dataclasses import dataclass
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any

DASHBOARD = "/rest/api/latest/dashboard/pull-requests"
ELSEWHERE = "/elsewhere"
REDIRECTS = (301, 302, 303, 307, 308)
# What the server writes beside a refusal; no reason the radar gives may repeat it.
SERVER_WORDS = "Authentication failed. Please check your credentials and try again."
UPDATED_MS = 1795943700000  # 2026-11-29T09:15:00Z
CLONE_HOST = "git.acme.example"


@dataclass(frozen=True)
class Asked:
    path: str
    query: dict[str, str]
    authorization: str | None


class StandIn(ThreadingHTTPServer):
    daemon_threads = True

    def __init__(self, token: str) -> None:
        super().__init__(("127.0.0.1", 0), _Handler)
        self.token = token
        self.review_requested: list[dict[str, Any]] = []
        self.authored: list[dict[str, Any]] = []
        self.status = 200
        self.raw: bytes | None = None
        self.asked: list[Asked] = []

    @property
    def address(self) -> str:
        return f"http://127.0.0.1:{self.server_port}"

    def start(self) -> None:
        # A short poll, because stopping waits for one and every test stops its server.
        threading.Thread(target=self.serve_forever, kwargs={"poll_interval": 0.01}, daemon=True).start()

    def stop(self) -> None:
        self.shutdown()
        self.server_close()


class _Handler(BaseHTTPRequestHandler):
    server: StandIn

    def do_GET(self) -> None:
        stand_in = self.server
        parts = urllib.parse.urlsplit(self.path)
        query = dict(urllib.parse.parse_qsl(parts.query))
        stand_in.asked.append(Asked(parts.path, query, self.headers.get("Authorization")))
        if stand_in.status in REDIRECTS:
            self._answer(stand_in.status, b"", location=f"{stand_in.address}{ELSEWHERE}")
        elif parts.path != DASHBOARD:
            self._answer(404, _errors("Not found"))
        elif self.headers.get("Authorization") != f"Bearer {stand_in.token}":
            self._answer(401, _errors(SERVER_WORDS))
        elif stand_in.status != 200:
            self._answer(stand_in.status, _errors(SERVER_WORDS))
        elif stand_in.raw is not None:
            self._answer(200, stand_in.raw)
        else:
            listed = stand_in.review_requested if query.get("role") == "REVIEWER" else stand_in.authored
            page = {"size": len(listed), "limit": 50, "isLastPage": True, "start": 0, "values": listed}
            self._answer(200, json.dumps(page).encode("utf-8"))

    def _answer(self, status: int, body: bytes, location: str | None = None) -> None:
        self.send_response(status)
        self.send_header("Content-Type", "application/json;charset=UTF-8")
        self.send_header("Content-Length", str(len(body)))
        if location is not None:
            self.send_header("Location", location)
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, format: str, *args: Any) -> None:
        """Nothing on standard error: a test's output is what the command wrote."""


def _errors(message: str) -> bytes:
    return json.dumps({"errors": [{"context": None, "message": message, "exceptionName": None}]}).encode("utf-8")


def participant(name: str, display_name: str, role: str, status: str = "UNAPPROVED") -> dict[str, Any]:
    return {
        "user": {
            "name": name,
            "emailAddress": f"{name}@acme.example",
            "active": True,
            "displayName": display_name,
            "id": 101,
            "slug": name,
            "type": "NORMAL",
            "links": {"self": [{"href": f"https://{CLONE_HOST}/users/{name}"}]},
        },
        "role": role,
        "approved": status == "APPROVED",
        "status": status,
    }


def pull(
    base: str,
    project: str,
    slug: str,
    number: int,
    title: str,
    author: tuple[str, str] = ("dana.whitfield", "Dana Whitfield"),
    reviewers: tuple[str, ...] = ("UNAPPROVED",),
    **extra: Any,
) -> dict[str, Any]:
    """One pull request as the dashboard gives it; ``reviewers`` is the status of each one asked."""
    repository = {
        "slug": slug,
        "id": 7,
        "name": slug,
        "hierarchyId": "e3c939f9ef4a7fae272e",
        "scmId": "git",
        "state": "AVAILABLE",
        "statusMessage": "Available",
        "forkable": True,
        "project": {"key": project, "id": 3, "name": project.title(), "public": False, "type": "NORMAL"},
        "public": False,
        "archived": False,
        "links": {
            "clone": [
                {"href": f"https://{CLONE_HOST}/scm/{project.lower()}/{slug}.git", "name": "http"},
                {"href": f"ssh://git@{CLONE_HOST}:7999/{project.lower()}/{slug}.git", "name": "ssh"},
            ],
            "self": [{"href": f"{base}/projects/{project}/repos/{slug}/browse"}],
        },
    }
    return {
        "id": number,
        "version": 2,
        "title": title,
        "description": "What it changes and why.",
        "state": "OPEN",
        "open": True,
        "closed": False,
        "draft": False,
        "createdDate": UPDATED_MS - 86_400_000,
        "updatedDate": UPDATED_MS,
        "fromRef": {"id": "refs/heads/feature", "displayId": "feature", "type": "BRANCH", "repository": repository},
        "toRef": {"id": "refs/heads/main", "displayId": "main", "type": "BRANCH", "repository": repository},
        "locked": False,
        "author": participant(*author, role="AUTHOR"),
        "reviewers": [
            participant(f"reviewer-{place}", f"Reviewer {place}", "REVIEWER", status)
            for place, status in enumerate(reviewers, start=1)
        ],
        "participants": [],
        "links": {"self": [{"href": f"{base}/projects/{project}/repos/{slug}/pull-requests/{number}"}]},
        **extra,
    }
