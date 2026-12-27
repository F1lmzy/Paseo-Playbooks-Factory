#!/usr/bin/env python3

from factory import clean, emit, event, fetch, field, parse, persist, records, require


def validate(review, sha):
    require(
        review["commit"] == sha and isinstance(review["evidence"], str) and review["evidence"].strip(),
        "Review lacks SHA or evidence",
    )
    verdict = review["verdict"]
    rows = review["findings"]
    records(
        rows,
        "id category severity file symbol line requirement counterexample "
        "expected actual evidence confidence repair",
    )
    require(verdict in ("pass", "changes_requested", "blocked"), "Unknown verdict")
    require(
        verdict == "blocked" or bool(rows) == (verdict == "changes_requested"),
        "Inconsistent review verdict",
    )
    for row in rows:
        require(row["severity"] in ("P0", "P1", "P2"), "Invalid severity")
        require(row["confidence"] in ("confirmed", "suspected"), "Invalid confidence")
        if row["confidence"] != "confirmed":
            require(verdict == "blocked", "Unconfirmed review must escalate")
    return verdict


if __name__ == "__main__":
    sha = field("verified")
    clean(sha)
    receipt = field("receipt")
    require(fetch(receipt)["commit"] == sha, "Verification receipt mismatch")
    review = parse("review", field("review"))
    verdict = validate(review, sha)
    artifact = persist({"receipt": receipt, "review": review})
    event("review", verdict=verdict, sha=sha, artifact=artifact)
    require(verdict != "blocked", f"Human review required: {artifact}")
    fixes = [
        f"{r['file']}:{r['line']} {r['counterexample']} -> {r['repair']}" for r in review["findings"]
    ]
    emit(verdict, f"{verdict} {artifact}: " + "; ".join(fixes)[:1400], approval=artifact)
