# ScoreLocal working contract

Read the current task and docs/plan/architect/continuation-2026-11-25.md before editing. The user's requested framework is E:/Work Hold/.instruction/instructions-main/instructions-main. Read its framework workflow and role-specific skills when available. Record the version actually read. Coordinate file ownership before parallel edits.

## Executable checks

Run npm ci, npm run test:lint and npm run lint at repository root for JavaScript changes. The inline scripts in index.html are part of the shipped app and must be linted. Treat errors as failures. Declare externally provided globals explicitly after checking their script entry point. Keep negative lint probes working.

ESLint currently enforces undefined identifiers in browser JavaScript, duplicate keys, unreachable code, const assignment and React hook order. Domain rules and visual correctness require additional tests and review. Record checks that were skipped or failed.

## Data and verification

Audio source hash and sample rate define the time anchor. Preserve IDs and provenance through edits. Backend commands must validate and persist coherent revisions. Both editor tabs consume the same accepted revision. Use temporary sessions for destructive and concurrency tests.

For each task record the changed entry point, inputs, expected output, failure path and verification evidence. Check UI changes in the browser and inspect exported PDFs when print behavior changes. Old reports are historical evidence tied to their tested revision. Mark current work complete only after current checks pass.

Keep plan Markdown as the editable source. Regenerate its HTML with tools/render_plan.py. Follow task dependencies and acceptance tests in the continuation plan.
