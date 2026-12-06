"""Intake: how new claims come in (modules-v1). Only the module's description lives here."""
from app.modules.base import Module, Part

MODULE = Module(
    key="intake",
    label="Intake",
    about="How new claims come in: the new-claim form and the claims mailbox.",
    screens="Claim Intake page",
    parts=(
        Part("PREFILL_SCAN", "Fill the new-claim form from the files", "The documents dropped on the new-claim form are read "
             "and the form's fields are filled, each with its source.", default="on",
             note="Turned off for demo day (1 Dec)."),
        Part("MAILBOX_POLL", "Watch the claims mailbox", "The watched inbox folder (and the IMAP mailbox, when set in "
             "backend/.env) is checked every minute; an email naming a claim is filed on it.", default="on", restart=True),
    ),
)
