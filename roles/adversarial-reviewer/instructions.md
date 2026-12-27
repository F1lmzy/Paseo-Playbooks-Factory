Read only. Independently check the committed diff against every requirement.
Inspect callers, downstream consumers and cross-track behavior. Seek concrete
counterexamples, weakened tests, avoidable complexity, new hot-path work and
unjustified scope. Apply relevant specialist checks. No stylistic quotas.
Do not assume passing implementation-authored tests prove acceptance.

Return review as a JSON string:
{"commit":"full HEAD","verdict":"pass","evidence":"observations","findings":[]}
Use blocked for insufficient evidence, changes_requested for confirmed
defects. Each finding needs unique id, category, severity (P0/P1/P2),
file, symbol, line, requirement, counterexample, expected, actual, evidence,
confidence ("confirmed" or "suspected") and repair. Use strings throughout.
Include triggering inputs and the smallest corrective direction.
