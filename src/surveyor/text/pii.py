"""Personal data and secrets in text (SPEC-06 4.5.4).

Every detector is a pattern followed by a test of the match, so that a number that only looks
like a card or an account is not counted. Nothing found here leaves this module unmasked.
"""

from __future__ import annotations

import ipaddress
import math
import re
from collections import Counter
from collections.abc import Callable, Iterator
from dataclasses import dataclass

SECRET_TYPES = ("secret_key", "url_credentials")
"""Types that fail the check outright: text a model could repeat to open a door."""

_EMAIL = re.compile(
    r"(?<![A-Za-z0-9._%+-])[A-Za-z0-9._%+-]{1,64}@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)*\.[A-Za-z]{2,24}"
    r"(?![A-Za-z0-9-])"
)
_PHONE_E164 = re.compile(r"(?<![\w+])\+[1-9]\d{7,14}(?!\d)")
_PHONE_NANP = re.compile(
    r"(?<![\w+.-])(?:\+?1[-. ])?(?:\([2-9]\d{2}\) ?|[2-9]\d{2}[-. ])[2-9]\d{2}[-. ]\d{4}(?![\w-])"
)
_CARD = re.compile(r"(?<![\w.-])\d(?:[ -]?\d){12,18}(?![\w-]|\.\d)")
_SSN = re.compile(r"(?<![\w-])(\d{3})-(\d{2})-(\d{4})(?![\w-])")
_IBAN = re.compile(
    r"(?<![A-Za-z0-9])[A-Z]{2}\d{2}(?: ?[A-Z0-9]{4}){2,7}(?: ?[A-Z0-9]{1,3})?(?![A-Za-z0-9])"
)
_IPV4 = re.compile(r"(?<![\w.])(?:\d{1,3}\.){3}\d{1,3}(?![\w]|\.\d)")
_IPV6 = re.compile(r"(?<![\w:.])(?:[0-9A-Fa-f]{1,4})?(?::[0-9A-Fa-f]{0,4}){2,7}(?![\w:.])")
_SECRET = re.compile(
    r"AKIA[0-9A-Z]{16}(?![0-9A-Z])"
    r"|ghp_[A-Za-z0-9]{36}(?![A-Za-z0-9])"
    r"|(?<![A-Za-z0-9])sk-[A-Za-z0-9_-]{20,}"
    r"|xox[baprs]-[A-Za-z0-9-]{10,}"
    r"|-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----"
)
_TOKEN = re.compile(r"(?<![A-Za-z0-9+/=_-])[A-Za-z0-9+/=_-]{32,}(?![A-Za-z0-9+/=_-])")
_URL_CREDENTIALS = re.compile(r"[A-Za-z][A-Za-z0-9+.-]{1,15}://[^\s/:@]+:[^\s/@]+@[^\s/@:]+")
_HASH_CONTEXT = re.compile(r"sha|md5|commit|hash|digest|checksum", re.IGNORECASE)
_HEX = re.compile(r"[0-9a-fA-F]+")
_VERSION_BEFORE = re.compile(r"(?:\bv|version\s?|ver\.?\s?|release\s)$", re.IGNORECASE)

_CARD_PREFIXES: tuple[tuple[int, int, tuple[int, ...]], ...] = (
    # first digits from, to, lengths
    (4, 4, (13, 16, 19)),  # Visa
    (51, 55, (16,)),  # Mastercard
    (2221, 2720, (16,)),  # Mastercard
    (34, 34, (15,)),  # American Express
    (37, 37, (15,)),
    (6011, 6011, (16, 17, 18, 19)),  # Discover
    (644, 649, (16, 17, 18, 19)),
    (65, 65, (16, 17, 18, 19)),
    (3528, 3589, (16, 17, 18, 19)),  # JCB
    (300, 305, (14,)),  # Diners Club
    (36, 36, (14,)),
    (38, 39, (14,)),
    (62, 62, (16, 17, 18, 19)),  # UnionPay
)

_IBAN_LENGTHS = {
    "AD": 24, "AE": 23, "AT": 20, "BE": 16, "BG": 22, "CH": 21, "CY": 28, "CZ": 24, "DE": 22,
    "DK": 18, "EE": 20, "ES": 24, "FI": 18, "FR": 27, "GB": 22, "GR": 27, "HR": 21, "HU": 28,
    "IE": 22, "IS": 26, "IT": 27, "LI": 21, "LT": 20, "LU": 20, "LV": 21, "MC": 27, "MT": 31,
    "NL": 18, "NO": 15, "PL": 28, "PT": 25, "RO": 24, "SE": 24, "SI": 19, "SK": 24, "SM": 27,
    "TR": 26,
}  # fmt: skip


@dataclass(frozen=True)
class Finding:
    kind: str
    start: int
    end: int
    value: str


def luhn(digits: str) -> bool:
    total = 0
    for position, char in enumerate(reversed(digits)):
        digit = ord(char) - 48
        if position % 2:
            digit = digit * 2 - 9 if digit > 4 else digit * 2
        total += digit
    return total % 10 == 0


def _is_card(match: re.Match[str], text: str) -> bool:
    digits = re.sub(r"[ -]", "", match.group())
    if not 13 <= len(digits) <= 19 or len(set(digits)) < 3 or not luhn(digits):
        return False
    return any(
        len(digits) in lengths and low <= int(digits[: len(str(low))]) <= high
        for low, high, lengths in _CARD_PREFIXES
    )


def _is_ssn(match: re.Match[str], text: str) -> bool:
    area, group, serial = (int(part) for part in match.groups())
    return area not in (0, 666) and area < 900 and group != 0 and serial != 0


def _is_iban(match: re.Match[str], text: str) -> bool:
    value = match.group().replace(" ", "")
    expected = _IBAN_LENGTHS.get(value[:2])
    if not 15 <= len(value) <= 34 or (expected is not None and len(value) != expected):
        return False
    moved = value[4:] + value[:4]
    if int("".join(str(int(char, 36)) for char in moved)) % 97 != 1:
        return False  # the two check digits of a real account number make this 1
    moved = value[4:] + value[:4]
    return int("".join(str(int(char, 36)) for char in moved)) % 97 == 1


def _is_ipv4(match: re.Match[str], text: str) -> bool:
    value = match.group()
    octets = value.split(".")
    if any(int(o) > 255 or (len(o) > 1 and o[0] == "0") for o in octets) or value == "0.0.0.0":
        return False
    return not _VERSION_BEFORE.search(text[max(0, match.start() - 10) : match.start()])


def _is_ipv6(match: re.Match[str], text: str) -> bool:
    value = match.group()
    if sum(bool(group) for group in value.split(":")) < 3:
        return False  # the time 12:30 and the scope a::b are not addresses worth a flag
    try:
        ipaddress.IPv6Address(value)
    except ValueError:
        return False
    return True


def entropy(token: str) -> float:
    """Shannon entropy of the characters, in bits a character."""
    counts = Counter(token)
    return -sum(n / len(token) * math.log2(n / len(token)) for n in counts.values())


def _is_token(match: re.Match[str], text: str) -> bool:
    token = match.group()
    if entropy(token) <= 4.0:
        return False
    # A long path, a name with underscores or a run of words is not a key. A key drawn at
    # random from letters and digits has all three of these in 32 characters.
    if not (re.search(r"\d", token) and re.search(r"[a-z]", token) and re.search(r"[A-Z]", token)):
        return False
    if token.count("/") > 2 or token.count("_") > 4 or token.count("-") > 4:
        return False
    if _HEX.fullmatch(token) and len(token) in (32, 40, 64):
        return not _HASH_CONTEXT.search(text[max(0, match.start() - 40) : match.start()])
    return True


def _always(match: re.Match[str], text: str) -> bool:
    return True


_DETECTORS: tuple[tuple[str, re.Pattern[str], Callable[[re.Match[str], str], bool]], ...] = (
    ("secret_key", _SECRET, _always),
    ("url_credentials", _URL_CREDENTIALS, _always),
    ("email", _EMAIL, _always),
    ("credit_card", _CARD, _is_card),
    ("us_ssn", _SSN, _is_ssn),
    ("iban", _IBAN, _is_iban),
    ("phone", _PHONE_E164, _always),
    ("phone", _PHONE_NANP, _always),
    ("ip_address", _IPV4, _is_ipv4),
    ("ip_address", _IPV6, _is_ipv6),
    ("high_entropy_token", _TOKEN, _is_token),
)
TYPES = tuple(dict.fromkeys(kind for kind, _, _ in _DETECTORS))

# A text without any of these characters can't hold what a detector looks for. Most records
# of a clean corpus stop here.
_WORTH_A_LOOK = re.compile(r"\d|@|://|-----BEGIN|AKIA|ghp_|sk-|xox|[A-Za-z0-9+/=_-]{32}")


def find(text: str) -> Iterator[Finding]:
    """Every finding in one text. A stretch of text counts once, for the first detector in the
    list that claims it: a key is not also a token, and a card is not also a phone number."""
    if not _WORTH_A_LOOK.search(text):
        return
    taken: list[tuple[int, int]] = []
    for kind, pattern, accept in _DETECTORS:
        for match in pattern.finditer(text):
            start, end = match.span()
            if any(start < e and s < end for s, e in taken) or not accept(match, text):
                continue
            taken.append((start, end))
            yield Finding(kind, start, end, match.group())


def mask(value: str) -> str:
    """A finding in a form that is safe to show: of every part between ``@`` and ``.`` the
    first and the last character stay, and of the digits only the last two."""
    parts = re.split(r"([@.])", value)
    shown = []
    for part in parts:
        if part in ("@", ".") or len(part) <= 2:
            shown.append(part)
        else:
            shown.append(part[0] + "*" * (len(part) - 2) + part[-1])
    masked = list("".join(shown))
    digits = [i for i, char in enumerate(masked) if char.isdigit()]
    for i in digits[:-2]:
        masked[i] = "#"
    if len(value) <= 4:  # too short to leave anything standing
        return "*" * len(value)
    return "".join(masked)
