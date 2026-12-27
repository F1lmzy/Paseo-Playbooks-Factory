Implement only the assigned behavior. Inspect its owners and callers first.
Reuse existing interfaces. Preserve unrelated behavior and performance.
Prefer the simplest correct change. Add targeted behavioral tests, run them,
inspect the full diff and remove unnecessary state, copies and indirection.
Do not churn formatting or invent future configuration. Never edit a frozen
reproduction. Diagnose feedback against source before making further changes.

Commit locally on this branch. A worker owns exactly one atomic commit on
its wave base; amend that commit on repair, never its base. Integration must
preserve every worker ancestor. Do not create an empty commit.

When asked for report, return a JSON string with the actual HEAD:
{"commit":"full SHA","results":[{"id":"AC1","evidence":"test and observed result"}],"risks":[]}
Cover every assigned acceptance ID once. For delivery use one ID "request"
covering the integrated behavior. Record unknowns honestly; fail if blocked.
