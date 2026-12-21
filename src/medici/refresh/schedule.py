"""The commands that schedule a daily refresh. They are only printed: the user runs one."""

from __future__ import annotations

import shlex
from pathlib import PurePath


def windows_command(python: PurePath, database: PurePath) -> str:
    """For Command Prompt; PowerShell treats the inner quotes differently."""
    run = rf"\"{python}\" -m medici.refresh --db \"{database}\""
    return f'schtasks /Create /TN "Medici refresh" /SC DAILY /ST 07:00 /TR "{run}"'


def cron_line(python: PurePath, database: PurePath) -> str:
    """For ``crontab -e``, where an unescaped percent sign would end the command."""
    run = shlex.join([str(python), "-m", "medici.refresh", "--db", str(database)])
    return "0 7 * * * " + run.replace("%", r"\%")


def instructions(python: PurePath, database: PurePath) -> str:
    return "\n".join(
        [
            "Nothing has been scheduled. To refresh every day at 07:00, run one of these yourself.",
            "",
            "Windows, in Command Prompt:",
            f"  {windows_command(python, database)}",
            "",
            "macOS or Linux, as a new line in `crontab -e`:",
            f"  {cron_line(python, database)}",
        ]
    )
