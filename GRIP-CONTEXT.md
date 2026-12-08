# GRIP -- CONTEXT

Last session: Session-292
Updated: 2026-12-08T19:04:21+00:00

## What got done
TechniRx started: Accuro research, product spec, standard document set, repository Technipresent/TechniRX, onboarded to SYNC via STAMP (tenant technirx). SYNC verification repaired across runs 4 to 11: answer jobs now run the full claim checker, answer text and progress restored, extractor cut-off fixed, health claims general and one finding each, health answer prompt reads every result and ties symptoms to causes, dossier records GRIP deciding rule and checker scores, job deadline 45 minutes, GRIP exchange submit-then-poll with 40-minute bound, 64 claims at once (SYNC commits f78531a through e8e2015). GRIP: health subject matching, no false contradictions (denial must be entailed and corroborated), near-certain second source corroborates, short forms anchor, thorough search of all 55 trusted health sites with every page read, PDFs, rate-limit waits, separate connection pools, relevant-passage filter, submit-then-poll jobs (GRIP commits d1d5c35 through d5eb26d). Three-role TechniRx prototype (patient chat in five languages, office administrator one-time links and resubmit, physician staged live view) published and committed; Claude Code handoff specs/TECHNIRX-ROLES-AND-INTAKE-HANDOFF.md pushed and Claude Code began Package 9.1. Full handover in D:\Technipresent\TechniRx\TechniRx-HANDOVER.md (TechniRx commit ca3f161).

## Immediate next action
Run 12: once Railway shows GRIP d5eb26d and SYNC e8e2015 live, run powershell -File scripts\sync-run.ps1 -Name run12 in D:\Technipresent\TechniRx and read logs\run12-*. Then review Claude Code's TechniRx pushes (Package 9.1 onward).

## Active blockers
GRIP checker throughput (two services on ordinary processors) may still limit verification; upgrade deferred. SYNC per-claim live progress feed not built yet. SYNC reasoning tree and re-reason from a fork (TechniRx ROAR 0006, 0007).

## Locked decisions this session
Working model from next session: Claude Code builds TechniRx under PRECISE; chat plus Founder do research, decisions, oversight and SYNC/GRIP fixes (SYNC and GRIP pushes need per-action approval). Trust first, speed and cost later; GRIP thorough with no arbitrary limits. Intake agent: expert-physician questions, no fixed count either way, stop when the picture is clear, no filler, every question states how to answer. Checker capacity upgrade deferred. GRIP must run as a single copy on Railway.
