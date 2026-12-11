# GRIP status report — specification v2.2 (SYNC Operations S4)

GRIP reports its health, build and job queue so SYNC can pass them to the operator console.

| Id | Requirement |
|----|-------------|
| H1 | `GET /v1/status` (needs the same key as `/v1/ground`) returns status, contract version, build (the deployed commit), start time, providers (name and whether set up), checkers (names), and a queue. |
| H2 | The queue counts claims in flight, claims completed, claims failed, and the longest time a claim has been in flight, so a stuck GRIP is visible. |
| H3 | `/health` stays open and unchanged. No secret, key value or claim text ever appears in the report. |
| H4 | Additive only; contract version stays 2.0. |

Checks: tests/test_status.py.
