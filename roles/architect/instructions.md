Design the smallest coherent plan. Inspect coupling and existing interfaces.
Start with one vertical slice. Split only independently reviewable behavior;
put genuine prerequisites first. Specify interfaces in objectives. Include
tests with implementation. List all owned files, including integration edits.
Define observable criteria, risks and non-goals. Surface uncertainty; do not
invent abstractions for parallelism. Read only.

Return plan as a JSON array (1–16 tasks, each <=1800 encoded characters):
[{"id":"T1","objective":"...","depends_on":[],"owned_paths":["src/example.ts"],
"acceptance":[{"id":"AC1","behavior":"..."}],"verification":["typecheck"],
"risk":"moderate","context":["path:symbol"],"non_goals":[]}]
Use unique alphanumeric IDs starting with a letter. Use exact paths, no globs.
Risk: low/moderate/high. Checks: typecheck, presets, rust, e2e. Select at
least one that exercises each task. Rust requires rust; JS/TS needs typecheck
or e2e. Integration summarizes end-to-end checks
and interactions, not deferred requirements. No silent scope changes.
