"""Validation for private local reviewer sign-in."""

import re
from unicodedata import normalize


def account_name(name):
    if not isinstance(name, str) or len(name) > 120 or any(ord(char) < 32 for char in name):
        raise ValueError("Enter your name using at most 120 characters.")
    display = " ".join(normalize("NFKC", name).split())
    if not display or len(display) > 120 or not any(char.isalpha() for char in display):
        raise ValueError("Enter your name.")
    return display, display.casefold()


def checked_pin(pin):
    if not isinstance(pin, str) or not re.fullmatch(r"[0-9]{4,12}", pin):
        raise ValueError("Enter a PIN of 4 to 12 digits.")
    return pin


def matching_login(store, name_key, pin):
    from .db import password_matches
    with store.db() as db:
        rows = db.execute("""SELECT r.id,r.role,r.state,a.pin_record FROM reviewer_logins a
            JOIN reviewers r ON r.id=a.reviewer WHERE a.name_key=? ORDER BY r.id""", (name_key,)).fetchall()
    matches = [row for row in rows if password_matches(pin, row["pin_record"])]
    return matches[0] if matches else None
