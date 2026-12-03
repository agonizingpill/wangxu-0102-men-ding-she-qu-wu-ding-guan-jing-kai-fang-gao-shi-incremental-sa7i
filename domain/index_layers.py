"""Keep version-local posting deltas and resolve their effective document owners."""
from collections import Counter
from dataclasses import dataclass
import re
import unicodedata

from runtime.errors import BusinessError
from domain import gate_types as types

WORD = re.compile(r"[a-z0-9]+|[\u3400-\u9fff]+", re.I)


def tokens(text):
    normal = unicodedata.normalize("NFKC", text).casefold()
    pieces = []
    for run in WORD.findall(normal):
        if ord(run[0]) < 0x3400:
            pieces.append(run)
        else:
            pieces.extend(run)
            pieces.extend(run[i:i+2] for i in range(len(run)-1))
    return pieces


@dataclass(frozen=True)
class Owner:
    edition: str
    series: str
    notice: str


def load(conn, key):
    item = conn.execute("SELECT * FROM index_editions WHERE code=?", (key,)).fetchone()
    if item is None:
        raise BusinessError("Index edition not recorded", 404)
    return item


def live(conn):
    return conn.execute("SELECT * FROM index_editions WHERE status='live'").fetchone()


def layers(conn, code):
    chain = []
    seen = set()
    while code is not None:
        if code in seen:
            raise BusinessError("Index inherits through a cyclic catalogue record")
        if len(chain) >= 180:
            raise BusinessError("Index lifetime exceeded one hundred and eighty layers without a fresh base")
        seen.add(code)
        row = load(conn, code)
        chain.append(row)
        code = row["inherits_from"]
    return list(reversed(chain))


def entries(conn, key):
    return [
        dict(row) for row in conn.execute(
            "SELECT series,replacement FROM entry_changes WHERE edition=? ORDER BY series", (key,),
        )
    ]


def effective(conn, code):
    joined = {}
    for stage in layers(conn, code):
        for move in entries(conn, stage["code"]):
            series = move["series"]
            if move["replacement"] is None:
                joined.pop(series, None)
            else:
                joined[series] = Owner(stage["code"], series, move["replacement"])
    return joined


def document(conn, row):
    fields = (row["headline"], row["public_note"], row["venue"], row["neighborhood"], row["entrance"])
    discovered = Counter(term for text in fields for term in tokens(text))
    # Headline terms carry an extra count, retaining a single sparse posting per word.
    discovered.update(tokens(row["headline"]))
    if not discovered:
        raise BusinessError("Notice must provide indexable public words")
    return discovered


def build_delta(conn, code):
    postings = 0
    count_docs = 0
    for change in entries(conn, code):
        key = change["replacement"]
        if key is None:
            continue
        tally = document(conn, types.notice_ref(conn, key))
        series = change["series"]
        conn.execute("INSERT INTO indexed_lengths VALUES (?,?,?)", (code, series, sum(tally.values())))
        conn.executemany("INSERT INTO edition_terms VALUES(?,?,?,?)",
                         ((code, series, term, length) for term, length in sorted(tally.items())))
        count_docs += 1
        postings += len(tally)
    return {"new_documents": count_docs, "new_postings": postings}


def postings_for(conn, own, terms):
    placeholder = ",".join("?" for _ in terms)
    hit = conn.execute(
        f"SELECT term,frequency FROM edition_terms WHERE edition=? AND series=? AND term IN ({placeholder})",
        (own.edition, own.series, *terms),
    ).fetchall()
    length = conn.execute("SELECT word_count FROM indexed_lengths WHERE edition=? AND series=?",
                          (own.edition, own.series)).fetchone()
    if length is None:
        row = types.notice_ref(conn, own.notice)
        computed = document(conn, row)
        return {term: computed[term] for term in terms if computed[term]}, sum(computed.values())
    return {word["term"]: word["frequency"] for word in hit}, length["word_count"]


def edition_result(conn, body, _role):
    types.shape(body, {"edition"})
    edition = load(conn, types.code(body["edition"], "edition"))
    active = effective(conn, edition["code"])
    layers_read = [
        {"edition": row["code"], "status": row["status"], "deltas": len(entries(conn, row["code"]))}
        for row in layers(conn, edition["code"])
    ]
    docs = conn.execute("SELECT count(*) FROM indexed_lengths WHERE edition=?", (edition["code"],)).fetchone()[0]
    posts = conn.execute("SELECT count(*) FROM edition_terms WHERE edition=?", (edition["code"],)).fetchone()[0]
    return {
        "edition": dict(edition),
        "layers": layers_read,
        "own_documents": docs,
        "own_postings": posts,
        "effective_notices": {scope: owner.notice for scope, owner in sorted(active.items())},
    }
