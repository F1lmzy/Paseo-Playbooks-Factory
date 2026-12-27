#!/usr/bin/env python3
"""Select only applicable skills. Escalate high risk and repeated failures."""

import json
import os
import re

from context import refresh
from factory import ROOT, digest, emit, event, fetch, field, git

FAST = "opencode-go/deepseek-v4.1-flash"
STRONG = "openai/gpt-6.3-astra"
RISK = r"\bauth(?!or\b)|permission|migrat|schema|concurr|\brace\b|destruct|payment|integrity|credential|security|cross.module|uncertain|performance|third.party|visual redesign"


def select(text):
    return [
        name
        for name, skill in json.loads((ROOT / "skills/catalog.json").read_text()).items()
        if re.search(skill["trigger"], text, re.IGNORECASE)
    ]


def intake():
    task = field("task")
    risk = re.search(RISK, task, re.IGNORECASE)
    simple = re.search(r"\b(typo|copy|wording|documentation|docs|label)\b", task, re.IGNORECASE)
    mode = "deep" if risk else "fast" if simple and len(task) < 220 else "standard"
    event("intake", mode=mode)
    if mode == "deep":
        raise SystemExit("High-risk request: start Workshop Feature Factory for plan approval")
    emit(mode=mode)


def route():
    packet = field("packet", "none")
    task = fetch(packet) if packet != "none" else {}
    text = json.dumps(task, separators=(",", ":")) if task else field("task", "")
    feedback = os.getenv("PLAYBOOK_FEEDBACK") or "Initial pass"
    attempt = int(os.environ["PLAYBOOK_ATTEMPT"])
    risk = (
        task.get("risk") == "high"
        or re.search(RISK, text, re.IGNORECASE)
        or field("manifest", "none") != "none"
        or field("repro", "none") != "none"
    )
    strong = risk or attempt >= 3 or "changes_requested" in feedback
    model = STRONG if strong else FAST
    skills = select(
        text + " " + field("plan", "") + (" repro" if field("repro", "none") != "none" else "")
    )
    paths = [ROOT / "skills" / s / "SKILL.md" for s in skills]
    event(
        "route",
        task=task.get("id", "request"),
        model=model,
        provider="pi",
        thinking="high",
        skills=skills,
        skill_hash=digest([p.read_text() for p in paths]),
        sha=git("rev-parse", "HEAD"),
    )
    extra = {"task": text} if task else {}
    feedback = feedback[:800] if task else feedback[:1500]
    while len(json.dumps({**extra, "feedback": feedback})) > 3500 and feedback:
        feedback = feedback[:-100]
    emit(
        model=model,
        skills=", ".join(skills) or "none",
        graph=refresh(),
        feedback=feedback or "Inspect full logs",
        **extra,
    )


if __name__ == "__main__":
    if os.getenv("PLAYBOOK_STEP_ID", "").endswith("intake"):
        intake()
    else:
        route()
