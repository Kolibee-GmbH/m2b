"""Opening the store, the tasks and the calendar this machine is configured for."""

from __future__ import annotations

import dataclasses

from m2b.calendar.base import Calendar
from m2b.calendar.factory import open_calendar
from m2b.config.machine import MachineConfig
from m2b.config.store_settings import load_store_settings
from m2b.paths import MachinePaths
from m2b.store.base import Store
from m2b.store.factory import open_store
from m2b.tasks.base import Tasks
from m2b.tasks.factory import open_tasks


def configured_store(config: MachineConfig, machine: MachinePaths) -> Store:
    return open_store(config.store, machine.temp_dir)


# What a view that waits for its answer (the band, the Cockpit) gives a tasks or calendar call at most,
# whatever longer time limit the settings name: a hanging backend costs it seconds, not the view.
TASKS_BUDGET_SECONDS = 10
CALENDAR_BUDGET_SECONDS = 10


def configured_tasks(config: MachineConfig, machine: MachinePaths, budget_seconds: int | None = None) -> Tasks:
    """The tasks backend and list ``store.json`` names, so every machine uses the same list; with
    ``budget_seconds`` each call keeps to the smaller of that and the configured time limit."""
    store = configured_store(config, machine)
    tasks = load_store_settings(store).tasks
    if budget_seconds is not None:
        tasks = dataclasses.replace(tasks, timeout_seconds=min(tasks.timeout_seconds, budget_seconds))
    return open_tasks(tasks, store, config.executables)


def configured_calendar(config: MachineConfig) -> Calendar:
    return open_calendar(config.calendar, config.executables)


def short_calendar(config: MachineConfig) -> MachineConfig:
    """The config with the calendar's time limit kept to ``CALENDAR_BUDGET_SECONDS``, for a view that waits."""
    seconds = min(config.calendar.timeout_seconds, CALENDAR_BUDGET_SECONDS)
    return dataclasses.replace(config, calendar=dataclasses.replace(config.calendar, timeout_seconds=seconds))
