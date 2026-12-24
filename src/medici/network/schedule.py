"""The commands that schedule a weekly re-check. They are only printed: the user runs them."""

from __future__ import annotations

import shlex
from pathlib import PurePath


def windows_command(python: PurePath, database: PurePath) -> str:
    """For Command Prompt; PowerShell treats the inner quotes differently."""
    run = rf"\"{python}\" -m medici.network --db \"{database}\""
    return f'schtasks /Create /TN "Medici saved people" /SC WEEKLY /D MON /ST 07:30 /TR "{run}"'


def cron_line(python: PurePath, database: PurePath) -> str:
    """For ``crontab -e``, where an unescaped percent sign would end the command."""
    run = shlex.join([str(python), "-m", "medici.network", "--db", str(database)])
    return "30 7 * * 1 " + run.replace("%", r"\%")


def instructions(python: PurePath, database: PurePath) -> str:
    return "\n".join(
        [
            "Nothing has been scheduled. To check your saved people's pages every Monday at 07:30,",
            "run one of these yourself.",
            "",
            "Windows, in Command Prompt:",
            f"  {windows_command(python, database)}",
            "",
            "macOS or Linux, as a new line in `crontab -e`:",
            f"  {cron_line(python, database)}",
        ]
    )
