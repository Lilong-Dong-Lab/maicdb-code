# Triage Labels

The skills' five canonical triage roles are used **verbatim as the label
strings** — there is no mapping table to consult:

`needs-triage` · `needs-info` · `ready-for-agent` · `ready-for-human` · `wontfix`

When a skill says "apply the AFK-ready triage label", that is
`ready-for-agent`, literally.

## Trigger clauses gate `ready-for-agent`

A ticket whose body carries a `Trigger (do NOT do before …)` clause is **not** `ready-for-agent` until the trigger fires. Deferring: remove `ready-for-agent` (keep the ticket open), run the ticket's census command, and record the result in a comment. Restoring: re-run the census when a new data tag ships; on a fired trigger, tick nothing — comment the count and re-apply the label.

The label is the surface every skill trusts; the body is the truth. A `/implement` run that picks a trigger-gated ticket by label alone builds work the ticket forbids — and CLAUDE.md's adjudication rule makes that override look legitimate at PR time. Witness: #12 carried `ready-for-agent` with an un-fired trigger (census 0 rows, 2026-11-07); caught only because the ticket body was read before scoping.
