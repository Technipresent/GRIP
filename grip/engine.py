"""GRIP engine: request intake -> search and read -> meaning check -> rules engine -> result."""
import asyncio
import threading
import time
from dataclasses import replace

from grip.contracts import CheckerScore, Claim, ClaimResult, GroundRequest, GroundResponse, LeadResult, Quote, Verdict
from grip.meaning import PairResult, PairVerdict, Thresholds, check_pairs
from grip.planner import plan
from grip.rules import decide
from grip.search import gather


class Engine:
    def __init__(self, providers: dict, reader, checkers: list, thresholds: Thresholds):
        if len(checkers) < 2:
            raise ValueError("GRIP requires two independent checkers")
        self.providers, self.reader, self.checkers, self.thresholds = providers, reader, checkers, thresholds
        self._lock = threading.Lock()
        self._in_flight: dict = {}            # claim id -> start time (monotonic); never the claim text (H3)
        self._completed = 0
        self._failed = 0

    def stats(self) -> dict:
        """H2: the job queue as the operator sees it."""
        with self._lock:
            now = time.monotonic()
            longest = max([now - t for t in self._in_flight.values()] or [0.0])
            return {"in_flight": len(self._in_flight), "completed": self._completed, "failed": self._failed,
                    "longest_in_flight_s": round(longest, 1) if self._in_flight else 0.0}

    async def ground_claim(self, claim: Claim) -> ClaimResult:
        key = f"{claim.id}:{id(claim)}"
        with self._lock:
            self._in_flight[key] = time.monotonic()
        try:
            result = await self._ground_claim(claim)
            with self._lock:
                self._completed += 1
            return result
        except BaseException:
            with self._lock:
                self._failed += 1
            raise
        finally:
            with self._lock:
                self._in_flight.pop(key, None)

    async def _ground_claim(self, claim: Claim) -> ClaimResult:
        outcome = await gather(claim, plan(claim), self.providers, self.reader)
        outcome, pairs = await self._choose_passages(claim, outcome)
        if pairs is None:
            pairs = await check_pairs(claim.text, [ev.passage for ev in outcome.evidence],
                                      self.checkers, self.thresholds)
        pairs = await self._confirm_denials(claim, [ev.passage for ev in outcome.evidence], pairs)
        judged = list(zip(outcome.evidence, pairs))
        d = decide(claim, outcome, judged)
        # v2.3 (SYNC-COMPLETENESS-SPEC C4): a cited page supports only when GRIP's own decision used it.
        used = {e.url for e in d.quotes} if d.verdict is Verdict.SUPPORTED else set()
        leads = [LeadResult(url=u, status=(("supports" if u in used else "does_not_support") if s == "read" else s))
                 for u, s in outcome.lead_status]
        return ClaimResult(
            leads=leads,
            id=claim.id, verdict=d.verdict, deciding_rule=d.rule, confidence=d.confidence,
            quotes=[Quote(text=e.quote, url=e.url, providers=list(e.providers)) for e in d.quotes],
            checker_scores=[CheckerScore(checker=s.checker, score=s.value, url=ev.url)
                            for ev, r in judged for s in r.scores],
        )

    async def _choose_passages(self, claim: Claim, outcome):
        """2026-12-08 (TechniRx run 9): a page may state the fact in a sentence other than the best word match.
        When a page offers other candidate windows, all are scored in one batch and the page keeps the window
        whose weaker checker score is highest."""
        if not any(ev.alternates for ev in outcome.evidence):
            return outcome, None
        flat, owner = [], []
        for k, ev in enumerate(outcome.evidence):
            for q, p in ((ev.quote, ev.passage),) + tuple(ev.alternates):
                flat.append((q, p))
                owner.append(k)
        try:
            scored = await check_pairs(claim.text, [p for _, p in flat], self.checkers, self.thresholds)
        except Exception:  # noqa: BLE001 -- keep the first window on any failure
            return outcome, None
        best: dict[int, tuple[float, int]] = {}
        for i, r in enumerate(scored):
            vals = [s.value for s in r.scores if s.value is not None]
            key = min(vals) if len(vals) == len(r.scores) and vals else -1.0
            if owner[i] not in best or key > best[owner[i]][0]:
                best[owner[i]] = (key, i)
        chosen, pairs = [], []
        for k, ev in enumerate(outcome.evidence):
            i = best[k][1]
            chosen.append(replace(ev, quote=flat[i][0], passage=flat[i][1], alternates=()))
            pairs.append(scored[i])
        return replace(outcome, evidence=tuple(chosen)), pairs

    async def _confirm_denials(self, claim: Claim, passages: list[str], pairs: list) -> list:
        """2026-12-08 (TechniRx run 6): both checkers score SUPPORT; a low score only means "not supported".
        A passage counts as contradicting only when both checkers find it supports the claim's negation."""
        idx = [i for i, r in enumerate(pairs) if r.verdict is PairVerdict.CONTRADICTS]
        if not idx:
            return pairs
        text = claim.text.strip()
        negated = "It is not true that " + text[:1].lower() + text[1:]
        try:
            neg = await check_pairs(negated, [passages[i] for i in idx], self.checkers, self.thresholds)
        except Exception:  # noqa: BLE001 -- unconfirmed denial is uncertain, never contradicted
            neg = []
        out = list(pairs)
        for k, i in enumerate(idx):
            confirmed = k < len(neg) and neg[k].verdict is PairVerdict.SUPPORTS
            if not confirmed:
                out[i] = PairResult(PairVerdict.UNCERTAIN, pairs[i].scores, pairs[i].errors)
        return out

    async def ground(self, request: GroundRequest) -> GroundResponse:
        results = await asyncio.gather(*(self.ground_claim(c) for c in request.claims))
        return GroundResponse(results=list(results))
