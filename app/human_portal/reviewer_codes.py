"""Generate and normalize offline, memorable reviewer credentials."""

from functools import lru_cache
from pathlib import Path
import re
import secrets

WORD_COUNT = 6


@lru_cache(maxsize=1)
def words():
    result = tuple(Path(__file__).with_name("reviewer_words.txt").read_text(encoding="ascii").splitlines())
    if len(result) != 2048 or len(set(result)) != 2048 or any(not re.fullmatch("[a-z]+", word) for word in result):
        raise ValueError("The reviewer word list is invalid.")
    return result


def generate_code():
    vocabulary = words()
    return "-".join(secrets.choice(vocabulary) for _ in range(WORD_COUNT))


def normalize_code(credential):
    candidate = credential.strip().lower()
    if re.fullmatch(r"[a-z]+(?:[-\s]+[a-z]+){" + str(WORD_COUNT - 1) + "}", candidate):
        return "-".join(re.split(r"[-\s]+", candidate))
    return credential
