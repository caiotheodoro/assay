"""Run every probe against one environment and collect the result.

The runner is deliberately dumb: it applies every registered probe and records
what happened, including what could not run and why. Deciding which probes are
worth running, and reading the results, is the Auditor agent's job -- keeping
that judgement out of here is what makes the numbers reproducible.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from .adapter import EnvAdapter
from .probes import all_probes
from .safe_regex import regex_work_budget
from .types import (
    DefectClass,
    Finding,
    ProbeResult,
    ProbeStatus,
    Severity,
    canonical_json,
    digest,
    sign,
)

#: Which verdicts make `assay audit` exit 1, by gate policy (`--fail-on`).
#:
#: `unverified` is the default and the strictest: only `VALID` exits 0. On the
#: shipped corpus that blocks every environment, the healthy ones included,
#: because some probe always lacks an input and the verdict is `UNVERIFIED`
#: (`results/gate_policy.json`). It answers "was everything checked and clean?".
#:
#: `defect` exits 1 only when a probe produced a finding or raised. It answers
#: "did the battery find something?" and is the policy that can sit in front of
#: a training run without blocking all of them. It lets a missed defect through
#: by construction -- the measured rates are in `results/gate_policy.json`.
#:
#: `critical` exits 1 only on a CRITICAL finding or a probe error.
#:
#: `INCONCLUSIVE` is in every set. Fail closed is not a policy choice.
GATE_POLICIES: dict[str, frozenset[str]] = {
    "unverified": frozenset({"INCONCLUSIVE", "INVALID", "DEFECTIVE", "UNVERIFIED"}),
    "defect": frozenset({"INCONCLUSIVE", "INVALID", "DEFECTIVE"}),
    "critical": frozenset({"INCONCLUSIVE", "INVALID"}),
}


@dataclass
class AuditReport:
    env_id: str
    ecosystem: str
    env_version: str
    results: list[ProbeResult] = field(default_factory=list)
    #: Every execution approval this audit asked for -- who was asked, what
    #: they were shown, and whether they were a human answering at the time or
    #: a standing approval left behind by a script.
    #:
    #: Deliberately outside `to_dict()`. The content digest identifies the
    #: probe output; folding an approval record into it would mean two audits
    #: that found exactly the same defects got different digests because one
    #: was answered at a keyboard and the other by `--yes`. The card renders it
    #: from here instead.
    approvals: list[dict[str, Any]] = field(default_factory=list)
    #: Judgements the Auditor applied, if one ran. Empty for every
    #: deterministic audit, and omitted from the card body when empty so
    #: that adding this field did not move a single existing digest.
    auditor_overrides: list[dict[str, Any]] = field(default_factory=list)

    # -- views -------------------------------------------------------------

    @property
    def ran_unattended(self) -> bool:
        """Whether anything ran on a standing approval rather than a live answer.

        False when nothing needed approval at all: a fixture environment is
        this repo's own Python and starts no container.
        """
        return any(a.get("granted") and not a.get("interactive") for a in self.approvals)

    @property
    def findings(self) -> list[Finding]:
        return [f for r in self.results for f in r.findings]

    @property
    def detected(self) -> set[DefectClass]:
        return {f.defect for f in self.findings}

    def by_status(self, status: ProbeStatus) -> list[ProbeResult]:
        return [r for r in self.results if r.status is status]

    @property
    def unchecked(self) -> set[DefectClass]:
        """Classes whose probe declined to run, so nothing here rules them out.

        The complement of `detected` that is *not* a clean bill of health. A
        reader who sees neither a finding nor this set may conclude the
        environment was checked and found clean; for anything in here, it was
        not checked at all.

        ERROR is deliberately excluded. A probe that declined for a stated
        reason made a judgement; a probe that crashed is a bug in Assay, and
        letting a crash quietly reclassify itself as "could not determine" is
        how a tool stops noticing its own failures.
        """
        from .probes import all_probes

        by_name = {p.name: p for p in all_probes()}
        out: set[DefectClass] = set()
        for result in self.by_status(ProbeStatus.NOT_APPLICABLE):
            # An Auditor withhold rewrites a DEFECT into NOT_APPLICABLE
            # (`auditor.py:_withhold`), keeping the family and probe name. That
            # is a probe that ran and found something, and an agent that then
            # deleted it -- the opposite of a probe nobody could run. Counting
            # it here would let the gate move a real finding out of `missed` and
            # inflate `recall_on_checkable`, which is precisely the self-flattery
            # the third state exists to prevent.
            if result.detail.get("auditor_override"):
                continue
            # A probe the caller could have run and did not is not a probe that
            # could not run. Leaving it in would exempt its classes from
            # `missed` on every default run, which is the same flattery in a
            # slower form.
            if result.detail.get("caller_input_missing"):
                continue
            probe = by_name.get(result.probe)
            if probe is not None:
                out.update(probe.detects)
        return out - self.detected

    @property
    def coverage(self) -> dict[str, int]:
        return {
            s.value: len(self.by_status(s))
            for s in (
                ProbeStatus.PASS,
                ProbeStatus.DEFECT,
                ProbeStatus.NOT_APPLICABLE,
                ProbeStatus.ERROR,
            )
        }

    @property
    def verdict(self) -> str:
        """Fail closed. An environment that could not be probed is not 'clean'."""
        if self.by_status(ProbeStatus.ERROR):
            return "INCONCLUSIVE"
        severities = {f.severity for f in self.findings}
        if Severity.CRITICAL in severities:
            return "INVALID"
        if severities:
            return "DEFECTIVE"
        if self.by_status(ProbeStatus.NOT_APPLICABLE):
            return "UNVERIFIED"
        return "VALID"

    @property
    def exit_code(self) -> int:
        return self.exit_code_for("unverified")

    def exit_code_for(self, fail_on: str = "unverified") -> int:
        """The exit code under a named gate policy. See `GATE_POLICIES`.

        `INCONCLUSIVE` blocks under every policy: a probe that raised is not
        evidence of health, and no policy is allowed to turn it into a pass.
        """
        try:
            blocking = GATE_POLICIES[fail_on]
        except KeyError:
            raise ValueError(f"unknown gate policy {fail_on!r}; choose from {sorted(GATE_POLICIES)}") from None
        return 1 if self.verdict in blocking else 0

    def to_dict(self) -> dict[str, Any]:
        body = {
            "env_id": self.env_id,
            "ecosystem": self.ecosystem,
            "env_version": self.env_version,
            "verdict": self.verdict,
            "coverage": self.coverage,
            "probes": [
                {
                    "family": r.family,
                    "probe": r.probe,
                    "status": r.status.value,
                    "reason": r.reason,
                    "findings": [
                        {
                            "defect": f.defect.value,
                            "severity": f.severity.value,
                            "task_id": f.task_id,
                            "evidence": f.evidence,
                        }
                        for f in r.findings
                    ],
                    "detail": r.detail,
                }
                for r in self.results
            ],
        }
        if self.auditor_overrides:
            body["auditor_overrides"] = self.auditor_overrides
        # A content digest identifies this card and catches corruption. It is
        # not tamper-evidence: anyone editing the body can recompute it. When
        # ASSAY_CARD_KEY is set the card also carries a keyed HMAC, which is.
        # Both attest the same bare body, so either can be checked alone.
        sig = sign(body)
        body["content_digest"] = digest(body)
        if sig is not None:
            body["hmac_sha256"] = sig
        return body

    def to_json(self) -> str:
        return canonical_json(self.to_dict())


def audit(adapter: EnvAdapter, ctx: dict[str, Any] | None = None) -> AuditReport:
    manifest = adapter.manifest()
    report = AuditReport(env_id=manifest.env_id, ecosystem=manifest.ecosystem, env_version=manifest.version)
    with regex_work_budget():
        for probe in all_probes():
            report.results.append(probe.run(adapter, ctx))
    # After the probes, not before: the approvals worth recording are the ones
    # the audit actually asked for, and an adapter that opens its container
    # lazily has not asked for any until a probe drives it.
    log = getattr(adapter, "approval_log", None)
    if callable(log):
        report.approvals = list(log())
    return report
