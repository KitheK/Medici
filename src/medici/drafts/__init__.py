"""Draft a first outreach email for the user to edit. Nothing here can send it."""

from medici.drafts.email import NAME_PLACEHOLDER, EmailDraft, draft_email
from medici.drafts.validate import DraftRejectedError

__all__ = ["NAME_PLACEHOLDER", "DraftRejectedError", "EmailDraft", "draft_email"]
