"""The public email guess. Nothing leaves this step without the label "unverified"."""

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass
from typing import Literal

from medici.email.infer import NoGuess, infer_address
from medici.fetch import Page

UNVERIFIED: Literal["unverified"] = "unverified"


@dataclass(frozen=True, slots=True)
class EmailGuess:
    address: str
    label: Literal["unverified"]
    evidence_urls: tuple[str, ...]
    has_mx: bool | None  # None when the lookup could not run

    def __post_init__(self) -> None:
        if self.label != UNVERIFIED:
            raise ValueError('an email guess is always labelled "unverified"')


def guess_email(
    name: str,
    domain: str,
    pages: Sequence[Page],
    *,
    mx_lookup: Callable[[str], bool | None],
) -> EmailGuess | NoGuess:
    """Guess one address from the company's published ones, or say why there is no guess.

    ``has_mx`` only says whether the domain takes mail. It never confirms the address.
    """
    inferred = infer_address(name, domain, pages)
    if isinstance(inferred, NoGuess):
        return inferred
    return EmailGuess(
        address=inferred.address,
        label=UNVERIFIED,
        evidence_urls=inferred.evidence_urls,
        has_mx=mx_lookup(inferred.address.rpartition("@")[2]),
    )
