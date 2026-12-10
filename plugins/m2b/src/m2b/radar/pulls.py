"""The pull requests in the radar: those that wait on the owner's review and his own that are open.

Code reads them with ``gh``, GitHub's command line, as the owner is logged in there: two searches,
``--review-requested=@me`` and ``--author=@me``, open ones only. Nothing is written to GitHub. Where
``gh`` cannot be asked, the radar says why, as it does for every source it did not read: ``gh`` is
not installed, not logged in (``gh`` exits 4 where it needs a login), or failed. ``radar.github`` in
the machine's config turns the reading off.

A second source, a Bitbucket Data Center (``radar.bitbucket``), gives its pull requests in the same
form, so the radar lists both alike; each pull request names the source it came from.
"""

from __future__ import annotations

import datetime
import json
import subprocess
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Any

GH_TIMEOUT_SECONDS = 20
# One search returns at most this many; a person with more open pull requests sees the newest.
SEARCH_LIMIT = 50
FIELDS = "repository,number,title,url,author,updatedAt,isDraft"
NOT_LOGGED_IN_EXIT = 4
NOT_FOUND = "gh not found"
NOT_LOGGED_IN = "gh not logged in"
FAILED = "gh failed"
TURNED_OFF = "turned off"
# A pull request nobody touched for this long is older: the Cockpit names such ones in one line.
OLDER_DAYS = 30
REVIEW_REQUESTED = "--review-requested=@me"
AUTHORED = "--author=@me"
# The name of this source, among the sources not read and on each of its pull requests.
GITHUB = "github"


@dataclass(frozen=True)
class PullRequest:
    repository: str
    number: int
    title: str
    url: str
    author: str | None
    updated: datetime.datetime | None
    draft: bool
    source: str = GITHUB
    # The addresses a topic's ``Repository:`` line can name the repository by, as remotes are written.
    addresses: tuple[str, ...] = ()
    # How many were asked to review it and how many of them approved; None where the source does not say.
    reviewers: int | None = None
    approved: int | None = None


@dataclass(frozen=True)
class PullRequests:
    review_requested: list[PullRequest]
    authored: list[PullRequest]
    # Why they could not be read, or None where both searches answered.
    not_read: str | None = None


def pull_requests(gh: Sequence[str], turned_on: bool = True) -> PullRequests:
    """The open pull requests that wait on the owner's review and his own, or why there are none."""
    if not turned_on:
        return PullRequests([], [], TURNED_OFF)
    found: dict[str, list[PullRequest]] = {}
    for search in (REVIEW_REQUESTED, AUTHORED):
        listed = _search(gh, search)
        if isinstance(listed, str):
            return PullRequests([], [], listed)
        found[search] = listed
    return PullRequests(found[REVIEW_REQUESTED], found[AUTHORED])


def _search(gh: Sequence[str], search: str) -> list[PullRequest] | str:
    """The pull requests one search finds, or why it found none."""
    command = [*gh, "search", "prs", search, "--state=open", "--json", FIELDS, "--limit", str(SEARCH_LIMIT)]
    try:
        result = subprocess.run(command, capture_output=True, text=True, timeout=GH_TIMEOUT_SECONDS)
    except FileNotFoundError:
        return NOT_FOUND
    except (OSError, subprocess.TimeoutExpired):
        return FAILED
    if result.returncode == NOT_LOGGED_IN_EXIT:
        return NOT_LOGGED_IN
    if result.returncode != 0:
        return FAILED
    try:
        listed = json.loads(result.stdout)
    except ValueError:
        return FAILED
    if not isinstance(listed, list):
        return FAILED
    return [pull for pull in (_pull(item) for item in listed) if pull is not None]


def _pull(item: Any) -> PullRequest | None:
    """One pull request as gh prints it; None for an item without its repository or number."""
    if not isinstance(item, dict):
        return None
    repository = item.get("repository")
    name = repository.get("nameWithOwner") if isinstance(repository, dict) else None
    number = item.get("number")
    if not isinstance(name, str) or not name or isinstance(number, bool) or not isinstance(number, int):
        return None
    author = item.get("author")
    login = author.get("login") if isinstance(author, dict) else None
    return PullRequest(
        repository=name,
        number=number,
        title=str(item.get("title") or ""),
        url=str(item.get("url") or ""),
        author=login if isinstance(login, str) and login else None,
        updated=_time(item.get("updatedAt")),
        draft=item.get("isDraft") is True,
        addresses=(f"github.com/{name}",),
    )


def _time(value: Any) -> datetime.datetime | None:
    if not isinstance(value, str):
        return None
    try:
        moment = datetime.datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None
    return moment if moment.utcoffset() is not None else None


def is_older(pull: PullRequest, today: datetime.date) -> bool:
    """Whether nobody touched the pull request for ``OLDER_DAYS`` before ``today``; one without a time is not."""
    return pull.updated is not None and pull.updated.astimezone().date() < today - datetime.timedelta(days=OLDER_DAYS)
