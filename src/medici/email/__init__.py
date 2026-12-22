"""Email format guess: from published addresses, then reported formats, or "no guess"."""

from medici.email.infer import NoGuess
from medici.email.label import EmailGuess, guess_email
from medici.email.mx import lookup_mx
from medici.email.public_format import (
    FormatReport,
    PublicFormatGuess,
    guess_from_reports,
    guess_with_reports,
)

__all__ = [
    "EmailGuess",
    "FormatReport",
    "NoGuess",
    "PublicFormatGuess",
    "guess_email",
    "guess_from_reports",
    "guess_with_reports",
    "lookup_mx",
]
