"""Email format guess: from the company's own published addresses, or "no guess"."""

from medici.email.infer import NoGuess
from medici.email.label import EmailGuess, guess_email
from medici.email.mx import lookup_mx

__all__ = ["EmailGuess", "NoGuess", "guess_email", "lookup_mx"]
