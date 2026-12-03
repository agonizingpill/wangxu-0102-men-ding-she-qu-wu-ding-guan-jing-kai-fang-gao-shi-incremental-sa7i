"""Validate local gate-opening evidence and public lookup input boundaries."""
from datetime import datetime, timezone
import re
import unicodedata

from runtime.errors import BusinessError

CODE = re.compile(r"[A-Z0-9][A-Z0-9-]{1,39}\Z")


def shape(body, required, optional=()):
    fields = set(required)
    missing = sorted(fields - set(body))
    extras = sorted(set(body) - fields - set(optional))
    if missing or extras:
        raise BusinessError("Invalid record fields; missing " + repr(missing) + ", unexpected " + repr(extras), 422)


def code(raw, field="code"):
    if not isinstance(raw, str) or not CODE.fullmatch(raw):
        raise BusinessError(f"{field} needs a gate-register identifier", 422)
    return raw


def text(raw, field, minimum=3, maximum=100):
    if not isinstance(raw, str):
        raise BusinessError(f"{field} must contain text", 422)
    trimmed = raw.strip()
    if not minimum <= len(trimmed) <= maximum or any(
        unicodedata.category(letter) in {"Cc", "Cs"} for letter in trimmed
    ):
        raise BusinessError(f"{field} has an invalid length or control character", 422)
    return trimmed


def count(raw, field, minimum, maximum):
    if type(raw) is not int or not minimum <= raw <= maximum:
        raise BusinessError(f"{field} must be an integer in the usable range", 422)
    return raw


def choice(raw, field, choices):
    if not isinstance(raw, str) or raw not in choices:
        raise BusinessError(f"{field} must have an authorized gate value", 422)
    return raw


def time(raw, field):
    if not isinstance(raw, str) or "T" not in raw:
        raise BusinessError(f"{field} needs an ISO date-time and offset", 422)
    try:
        parsed = datetime.fromisoformat(raw)
    except ValueError as error:
        raise BusinessError(f"{field} is not an ISO date-time", 422) from error
    if parsed.tzinfo is None:
        raise BusinessError(f"{field} needs an explicit UTC offset", 422)
    try:
        return stamp(parsed)
    except (ValueError, OverflowError) as error:
        raise BusinessError(f"{field} falls outside the supported date-time range", 422) from error


def stamp(moment):
    return moment.astimezone(timezone.utc).isoformat(timespec="microseconds").replace("+00:00", "Z")


def now():
    return stamp(datetime.now(timezone.utc))


def window(start, end):
    if end <= start:
        raise BusinessError("A notice interval must end after it starts", 422)
    return start, end


def utc_args(body, start, end):
    return window(time(body[start], start), time(body[end], end))


def notice_ref(conn, key):
    row = conn.execute(
        "SELECT n.*,s.gate,g.venue,g.neighborhood,g.entrance,r.verdict,r.proof_ref "
        "FROM gate_notices n JOIN notice_series s ON s.code=n.series JOIN roof_gates g ON g.code=s.gate "
        "LEFT JOIN content_reviews r ON r.notice=n.id WHERE n.id=?", (key,),
    ).fetchone()
    if row is None:
        raise BusinessError("Gate notice not registered", 404)
    return row
