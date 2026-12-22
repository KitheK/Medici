"""The commands that schedule refreshes. They are only printed: the user runs them."""

from __future__ import annotations

import shlex
from pathlib import PurePath

_DAILY = ("/TN \"Medici refresh\" /SC DAILY /ST 07:00", "0 7 * * *")
_AT_START = ("/TN \"Medici refresh at logon\" /SC ONLOGON", "@reboot")


def _arguments(database: PurePath, at_start: bool) -> list[str]:
    # At start-up, refresh only if a run was missed while the computer was off.
    return ["-m", "medici.refresh", "--db", str(database)] + (["--if-due"] if at_start else [])


def windows_command(python: PurePath, database: PurePath, *, at_logon: bool = False) -> str:
    """For Command Prompt; PowerShell treats the inner quotes differently."""
    arguments = " ".join(
        rf"\"{part}\"" if part == str(database) else part
        for part in _arguments(database, at_logon)
    )
    when = (_AT_START if at_logon else _DAILY)[0]
    return f'schtasks /Create {when} /TR "\\"{python}\\" {arguments}"'


def cron_line(python: PurePath, database: PurePath, *, at_boot: bool = False) -> str:
    """For ``crontab -e``, where an unescaped percent sign would end the command."""
    run = shlex.join([str(python), *_arguments(database, at_boot)])
    when = (_AT_START if at_boot else _DAILY)[1]
    return f"{when} " + run.replace("%", r"\%")


def instructions(python: PurePath, database: PurePath) -> str:
    return "\n".join(
        [
            "Nothing has been scheduled. To refresh every day at 07:00, and at start-up when a",
            "day was missed while the computer was off, run these yourself.",
            "",
            "Windows, in Command Prompt (the logon task may need Command Prompt run as",
            "administrator):",
            f"  {windows_command(python, database)}",
            f"  {windows_command(python, database, at_logon=True)}",
            "",
            "macOS or Linux, as new lines in `crontab -e`:",
            f"  {cron_line(python, database)}",
            f"  {cron_line(python, database, at_boot=True)}",
            "",
            "The web app also makes up a missed run when it starts. The two never run at once.",
        ]
    )
