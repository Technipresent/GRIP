# GRIP health care source set — specification v2.1 (additive to v2.0)

Founder direction 2026-12-08: GRIP stays and becomes more effective. Cause found: in production GRIP weighs sources
with a general list, so medical bodies earn no authority, guideline wording is blocked, and searches are not aimed at
the sources that hold the answer.

| Id | Requirement |
|----|-------------|
| G1 | A claim may carry `source_set` (SYNC sends the ratified Canada and United States set): `tier1`, `tier2`, `not_admissible`, `preprint` host lists. Absent: nothing changes. |
| G2 | With a source set: tier1 hosts weigh 3, tier2 weigh 2, everything else 1. One tier1 source corroborates; otherwise two independent owners. |
| G3 | With a source set: not_admissible hosts (Wikipedia, patient sites, forums) are never evidence, even where the general list rated them. |
| G4 | With a source set: the claim is also searched aimed at the tier1 and tier2 hosts (one query per group of five hosts, both providers). The earlier and alternatives queries are dropped for these claims. |
| G5 | With a source set: guideline wording (should, recommend, ought) is checkable against the guideline; it is not an opinion. Opinion words that are not guideline wording stay uncheckable. |
| G6 | Additive field only; contract version stays 2.0; callers that omit it get today's behaviour exactly. |

Checks: tests/test_health_source_set.py (G1–G6).
