"""The pull requests of a Bitbucket Data Center in the radar: those that wait on the owner's review and his own.

Code asks the server's REST API as the owner, with an HTTP access token of his: two reads of
``/rest/api/latest/dashboard/pull-requests``, open ones only and the newest first, ``role=REVIEWER``
with ``participantStatus=UNAPPROVED`` (he was asked and has neither approved nor asked for work) and
``role=AUTHOR``. Nothing is written to the server. The path, its parameters and the fields read are
those Atlassian documents for Bitbucket Data Center 9.4. Bitbucket Cloud has another API and is not
read.

m2b keeps no token. ``radar.bitbucket_token_command`` names a command of the owner's that prints it,
a keychain's or a password manager's. It is started without a shell for each read, with nothing to
read from, so one that asks for a password ends in its time limit and not in a prompt nobody sees.
The token lives in this process for the two requests. It goes to the server ``radar.bitbucket_url``
names and nowhere else: the machine's config takes no address but an https one (http only to this
machine itself), and a redirect is not followed, because the request that followed would carry the
token to wherever the answer points.

Where the lists cannot be read, the radar says why, as it does for every source it did not read. Each
reason is one of the texts below and holds no word the command or the server wrote, so neither can
put the token, or anything else, into what the radar prints. Without an address the source is not
set up: nothing is started, nothing is asked and nothing is said.
"""

from __future__ import annotations

import datetime
import json
import shlex
import subprocess
import urllib.parse
from collections.abc import Mapping
from typing import IO, TYPE_CHECKING, Any

from m2b.radar.pulls import TURNED_OFF, PullRequest, PullRequests

if TYPE_CHECKING:
    import urllib.request
    from email.message import Message

# The name of this source, among the sources not read and on each of its pull requests.
BITBUCKET = "bitbucket"
# The command reads a keychain: it answers at once or it waits for a person who is not there.
TOKEN_TIMEOUT_SECONDS = 5
# Short, because the radar waits on it and a server behind a VPN is out of reach for hours.
REQUEST_TIMEOUT_SECONDS = 10
# One list returns at most this many; a person with more open pull requests sees the newest.
PAGE_LIMIT = 50
MAX_ANSWER_BYTES = 8 * 1024 * 1024
DASHBOARD = "/rest/api/latest/dashboard/pull-requests"
REVIEW_REQUESTED: Mapping[str, str] = {"role": "REVIEWER", "state": "OPEN", "participantStatus": "UNAPPROVED"}
AUTHORED: Mapping[str, str] = {"role": "AUTHOR", "state": "OPEN"}
APPROVED = "APPROVED"
REFUSED_STATUSES = (401, 403)

NO_TOKEN_COMMAND = "no token command"
TOKEN_COMMAND_NOT_FOUND = "token command not found"
TOKEN_COMMAND_TIMED_OUT = "token command timed out"
TOKEN_COMMAND_FAILED = "token command failed"
NOT_REACHED = "server not reached"
NOT_TRUSTED = "certificate not trusted"
TOKEN_REFUSED = "token refused"
FAILED = "server failed"
# The reads that fail for a moment: no network, no VPN, a server that is restarting. What the others
# name stays so until the owner changes something.
PASSING = (NOT_REACHED, FAILED)


class _NotReadError(Exception):
    """Why the lists could not be read, as one of the reasons above."""

    def __init__(self, reason: str) -> None:
        super().__init__(reason)
        self.reason = reason


def pull_requests(url: str | None, token_command: str | None, turned_on: bool = True) -> PullRequests | None:
    """The open pull requests that wait on the owner's review and his own, or why there are none; None
    where no address is set, which is a source nobody set up."""
    if url is None:
        return None
    if not turned_on:
        return PullRequests([], [], TURNED_OFF)
    base = url.rstrip("/")
    try:
        token = _token(token_command)
        # The second list is not asked for where the first failed: the radar waits on each.
        review_requested = _listed(base, token, REVIEW_REQUESTED)
        authored = _listed(base, token, AUTHORED)
    except _NotReadError as error:
        return PullRequests([], [], error.reason)
    return PullRequests(review_requested, authored)


def _token(token_command: str | None) -> str:
    """What the owner's command prints, or the reason it printed no token."""
    if token_command is None:
        raise _NotReadError(NO_TOKEN_COMMAND)
    try:
        command = shlex.split(token_command)
        result = subprocess.run(
            command, stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=TOKEN_TIMEOUT_SECONDS
        )
    except FileNotFoundError:
        raise _NotReadError(TOKEN_COMMAND_NOT_FOUND) from None
    except subprocess.TimeoutExpired:
        raise _NotReadError(TOKEN_COMMAND_TIMED_OUT) from None
    except (OSError, ValueError, IndexError):
        raise _NotReadError(TOKEN_COMMAND_FAILED) from None
    token = result.stdout.strip()
    if result.returncode != 0 or not _is_a_token(token):
        raise _NotReadError(TOKEN_COMMAND_FAILED)
    return token


def _is_a_token(text: str) -> bool:
    """One word of visible ASCII: a line break or a space in it would write a header of its own."""
    return bool(text) and all("!" <= sign <= "~" for sign in text)


def _listed(base: str, token: str, wanted: Mapping[str, str]) -> list[PullRequest]:
    """The pull requests one read of the dashboard gives, or the reason it gave none."""
    asked = urllib.parse.urlencode({**wanted, "order": "NEWEST", "limit": str(PAGE_LIMIT)})
    body = _answer(f"{base}{DASHBOARD}?{asked}", token)
    try:
        page = json.loads(body) if len(body) <= MAX_ANSWER_BYTES else None
    except ValueError:
        page = None
    listed = page.get("values") if isinstance(page, dict) else None
    if not isinstance(listed, list):
        raise _NotReadError(FAILED)
    return [pull for pull in (_pull(item, base) for item in listed) if pull is not None]


def _answer(address: str, token: str) -> bytes:
    """What the server answers to one request with the token, or the reason it gave no answer."""
    # Loaded here and not at the top: every command loads this module, the hook before each prompt
    # among them, and only a read of a server that is set up opens a connection.
    import ssl
    import urllib.error
    import urllib.request
    from http.client import HTTPException

    class NoRedirect(urllib.request.HTTPRedirectHandler):
        def redirect_request(
            self, req: urllib.request.Request, fp: IO[bytes], code: int, msg: str, headers: Message, newurl: str
        ) -> urllib.request.Request | None:
            return None

    request = urllib.request.Request(
        address, headers={"Authorization": f"Bearer {token}", "Accept": "application/json", "User-Agent": "m2b"}
    )
    try:
        with urllib.request.build_opener(NoRedirect).open(request, timeout=REQUEST_TIMEOUT_SECONDS) as response:
            body: bytes = response.read(MAX_ANSWER_BYTES + 1)
    except urllib.error.HTTPError as error:
        error.close()
        raise _NotReadError(_answered(error.code)) from None
    except urllib.error.URLError as error:
        untrusted = isinstance(error.reason, ssl.SSLCertVerificationError)
        raise _NotReadError(NOT_TRUSTED if untrusted else NOT_REACHED) from None
    except OSError:
        raise _NotReadError(NOT_REACHED) from None
    except (HTTPException, ValueError):
        raise _NotReadError(FAILED) from None
    return body


def _answered(status: int) -> str:
    """The reason for an answer that is no list: the status is a number of the server's, never its words."""
    if status in REFUSED_STATUSES:
        return TOKEN_REFUSED
    return FAILED if status >= 500 else f"server answered {status}"


def _pull(item: Any, base: str) -> PullRequest | None:
    """One pull request as the server gives it; None for an item without its repository or number."""
    if not isinstance(item, dict):
        return None
    repository = _object(_object(item.get("toRef")).get("repository"))
    slug, key = _text(repository.get("slug")), _text(_object(repository.get("project")).get("key"))
    number = item.get("id")
    if slug is None or key is None or isinstance(number, bool) or not isinstance(number, int):
        return None
    user = _object(_object(item.get("author")).get("user"))
    asked = item.get("reviewers")
    reviewers = [reviewer for reviewer in asked if isinstance(reviewer, dict)] if isinstance(asked, list) else []
    return PullRequest(
        repository=f"{key}/{slug}",
        number=number,
        title=_text(item.get("title")) or "",
        url=_link(item, base, key, slug, number),
        author=_text(user.get("displayName")) or _text(user.get("name")),
        updated=_time(item.get("updatedDate")),
        # A server older than drafts names none.
        draft=item.get("draft") is True,
        source=BITBUCKET,
        addresses=_addresses(repository, base, key, slug),
        reviewers=len(reviewers),
        approved=sum(1 for reviewer in reviewers if reviewer.get("status") == APPROVED),
    )


def _object(value: Any) -> dict[str, Any]:
    return value if isinstance(value, dict) else {}


def _text(value: Any) -> str | None:
    return value if isinstance(value, str) and value else None


def _link(item: dict[str, Any], base: str, key: str, slug: str, number: int) -> str:
    """The pull request's page: the server's own link where it lies on the server asked, else one built
    from the address, so a click never leads to a place the answer alone names."""
    for link in _links(item, "self"):
        if link.startswith(f"{base}/"):
            return link
    quoted_key, quoted_slug = urllib.parse.quote(key, safe="~"), urllib.parse.quote(slug, safe="")
    return f"{base}/projects/{quoted_key}/repos/{quoted_slug}/pull-requests/{number}"


def _addresses(repository: dict[str, Any], base: str, key: str, slug: str) -> tuple[str, ...]:
    """The addresses the repository is cloned from, over https and over ssh, as the server names them
    and as its address gives them: a topic's ``Repository:`` line holds one of them."""
    host = urllib.parse.urlsplit(base).hostname or ""
    return (*_links(repository, "clone"), f"{base}/scm/{key}/{slug}", f"{host}/{key}/{slug}")


def _links(holder: dict[str, Any], kind: str) -> list[str]:
    listed = _object(holder.get("links")).get(kind)
    found = [_text(_object(link).get("href")) for link in listed] if isinstance(listed, list) else []
    return [link for link in found if link is not None]


def _time(value: Any) -> datetime.datetime | None:
    """A time the server gives in milliseconds since 1970."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    try:
        return datetime.datetime.fromtimestamp(value / 1000, tz=datetime.timezone.utc)
    except (OverflowError, OSError, ValueError):
        return None
