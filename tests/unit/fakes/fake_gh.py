"""A stand-in for ``gh search prs`` that prints the pull requests a JSON state file lists.

The state is ``{"review_requested": [...], "authored": [...], "exit": 0}``: each pull request as
``gh search prs --json repository,number,title,url,author,updatedAt,isDraft`` prints it. With
``--review-requested=@me`` it prints the first list, with ``--author=@me`` the second. ``exit`` 4
draws what gh 2.95 draws without a login and exits 4, as gh does where authentication is needed;
any other exit draws an error. Every call is appended to ``calls`` in the state.

Usage: python3 fake_gh.py <state file> search prs ...
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

NOT_LOGGED_IN_EXIT = 4


def main(state_path: Path, arguments: list[str]) -> int:
    state = json.loads(state_path.read_text(encoding="utf-8"))
    state.setdefault("calls", []).append(arguments)
    state_path.write_text(json.dumps(state), encoding="utf-8")
    exit_code = int(state.get("exit", 0))
    if exit_code == NOT_LOGGED_IN_EXIT:
        print("To get started with GitHub CLI, please run:  gh auth login", file=sys.stderr)
        return exit_code
    if exit_code:
        print("HTTP 502: Bad Gateway (https://api.github.com/search/issues)", file=sys.stderr)
        return exit_code
    if arguments[:2] != ["search", "prs"]:
        print(f"unknown command {arguments}", file=sys.stderr)
        return 1
    if "--review-requested=@me" in arguments:
        print(json.dumps(state.get("review_requested", [])))
    elif "--author=@me" in arguments:
        print(json.dumps(state.get("authored", [])))
    else:
        print(f"no search named in {arguments}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(Path(sys.argv[1]), sys.argv[2:]))
