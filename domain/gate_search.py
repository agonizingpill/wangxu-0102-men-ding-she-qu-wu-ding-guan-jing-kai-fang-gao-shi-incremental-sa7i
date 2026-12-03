"""Compute BM25 over live delta owners and endorse only visit-time gate instructions."""
from collections import Counter
from dataclasses import dataclass
import math

from runtime.errors import BusinessError
from domain import gate_types as types, index_layers, notice_controls, release_calendar


@dataclass(frozen=True)
class Inquiry:
    terms: tuple
    visit_at: str
    gate: str | None
    limit: int

    @classmethod
    def parse(cls, body, *, optional=()):
        types.shape(body, {"query"}, {"visit_at", "gate", "limit", *optional})
        phrase = types.text(body["query"], "query", 1, 160)
        words = tuple(dict.fromkeys(index_layers.tokens(phrase)))
        if not words:
            raise BusinessError("Ask with a venue or gate term", 422)
        gate = None if body.get("gate") is None else types.code(body["gate"], "gate")
        visit = types.time(body["visit_at"], "visit_at") if "visit_at" in body else types.now()
        return cls(words, visit, gate, types.count(body.get("limit", 10), "limit", 1, 30))


def score(term_hits, doc_len, average, idf):
    k1, bias = 1.2, .75
    normal = k1 * (1 - bias + bias * doc_len / max(1.0, average))
    return sum(idf[t] * hits * (k1 + 1) / (hits + normal) for t, hits in term_hits.items())


def possible(conn, mapping, question, cancelled):
    for key, source in sorted(mapping.items()):
        if key in cancelled:
            continue
        row = types.notice_ref(conn, source.notice)
        if question.gate is not None and row["gate"] != question.gate:
            continue
        hits, length = index_layers.postings_for(conn, source, question.terms)
        applies = row["schedule_start"] <= question.visit_at < row["schedule_end"]
        yield source, row, hits, length, applies


def search_on(conn, index, question, *, now):
    mapping = index_layers.effective(conn, index["code"]) if index is not None else {}
    revoked = notice_controls.terminations(conn)
    pins = notice_controls.pinned(conn, now)
    available = list(possible(conn, mapping, question, revoked))
    frequencies = Counter(term for _, _, hits, _, _ in available for term in hits)
    count = len(available)
    average = sum(entry[3] for entry in available) / count if count else 0
    idf = {term: math.log1p((count - frequency + .5) / (frequency + .5))
           for term, frequency in frequencies.items()}
    result = []
    outside = 0
    for source, row, hits, length, applies in available:
        if not hits:
            continue
        if not applies:
            outside += 1
            continue
        current_pin = pins.get(source.series)
        pinned = current_pin is not None and current_pin["notice"] == source.notice
        result.append({
            "notice": row["id"], "series": source.series, "indexed_in": source.edition,
            "gate": row["gate"], "entrance": row["entrance"], "venue": row["venue"], "headline": row["headline"],
            "public_note": row["public_note"], "disposition": row["disposition"],
            "open_from": row["schedule_start"], "open_until": row["schedule_end"], "admitted": row["admitted"],
            "proof_ref": row["proof_ref"], "pinned": pinned, "matching_terms": sorted(hits),
            "score": round(score(hits, length, average, idf), 8),
        })
    result.sort(key=lambda record: (-int(record["pinned"]), -record["score"], record["gate"], record["notice"]))
    return {
        "edition": index["code"] if index else None, "publication_digest": index["digest"] if index else None,
        "visit_at": question.visit_at, "hits": result[:question.limit], "total": len(result),
        "nolonger_applicable": outside, "indexed_documents": count,
    }


def public_search(conn, body, _role):
    question = Inquiry.parse(body)
    now = types.now()
    release_calendar.activate_due(conn, now)
    return search_on(conn, index_layers.live(conn), question, now=now)


def proof_search(conn, body, _role):
    question = Inquiry.parse(body, optional={"edition"})
    if "edition" not in body:
        raise BusinessError("Choose a working edition before previewing it", 422)
    chosen = index_layers.load(conn, types.code(body["edition"], "edition"))
    return {"visibility": chosen["status"], "preview": True, **search_on(conn, chosen, question, now=types.now())}


def answer(conn, body, _role):
    types.shape(body, {"gate", "at"})
    requested = types.code(body["gate"], "gate")
    lookup_at = types.time(body["at"], "at")
    now = types.now()
    result = conn.execute("SELECT * FROM roof_gates WHERE code=?", (requested,)).fetchone()
    if result is None:
        raise BusinessError("Requested rooftop gate not registered", 404)
    release_calendar.activate_due(conn, now)
    index = index_layers.live(conn)
    visible = index_layers.effective(conn, index["code"]) if index else {}
    cancelled = notice_controls.terminations(conn)
    matches = []
    for key, owner in sorted(visible.items()):
        row = types.notice_ref(conn, owner.notice)
        if key not in cancelled and row["gate"] == requested and row["schedule_start"] <= lookup_at < row["schedule_end"]:
            matches.append(dict(row))
    return {
        "gate": requested, "visit_at": lookup_at, "edition": index["code"] if index else None,
        "status": matches[0]["disposition"] if matches else "no_current_notice",
        "notice": matches[0]["id"] if matches else None, "entrance": result["entrance"],
        "admitted": matches[0]["admitted"] if matches else 0, "proof_ref": matches[0]["proof_ref"] if matches else None,
    }


def openings(conn, body, _role):
    types.shape(body, {"at"}, {"neighborhood"})
    visit = types.time(body["at"], "at")
    district = body.get("neighborhood")
    keyword = types.text(district, "neighborhood", 1, 100).casefold() if district is not None else None
    now = types.now()
    release_calendar.activate_due(conn, now)
    index = index_layers.live(conn)
    owners = index_layers.effective(conn, index["code"]) if index else {}
    cancelled = notice_controls.terminations(conn)
    rows = []
    for source in owners.values():
        if source.series in cancelled:
            continue
        notice = types.notice_ref(conn, source.notice)
        if keyword is not None and keyword not in notice["neighborhood"].casefold():
            continue
        if notice["schedule_start"] <= visit < notice["schedule_end"]:
            rows.append({
                "gate": notice["gate"], "venue": notice["venue"], "entrance": notice["entrance"],
                "neighborhood": notice["neighborhood"], "notice": notice["id"],
                "status": notice["disposition"], "admitted": notice["admitted"],
            })
    rows.sort(key=lambda r: (r["neighborhood"], r["gate"]))
    return {"edition": index["code"] if index else None, "visit_at": visit, "published_gate_windows": rows}
