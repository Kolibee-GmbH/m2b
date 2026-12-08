"""``cockpit go``: to the session in the owner's Cockpit folder (``m2b.cockpit_go``)."""

from __future__ import annotations

import argparse
import datetime

from m2b import cockpit_counts, cockpit_go
from m2b.commands import Context
from m2b.commands.output import print_json
from m2b.config.machine import load_machine_config


def cockpit_go_command(arguments: argparse.Namespace, context: Context) -> int:
    """Goes to the Cockpit and says how it went; a jump that could not be made is an answer too, so
    the tab and ``/cockpit`` say it, and the command ends with 0 either way."""
    config = load_machine_config(context.machine)
    went = cockpit_go.go(
        config.cockpit.folder, config.executables.get("herdr", "herdr"), context.environ, context.machine
    )
    cockpit_counts.write_event(
        context.machine, cockpit_counts.GO, datetime.datetime.now(), state=went.state, via=arguments.via
    )
    if arguments.json:
        print_json(went.as_json())
    else:
        print(went.message)
    return 0
