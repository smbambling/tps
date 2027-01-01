"""Risk acceptance (D-96): a team's decision to accept findings until a date. Pure.

An acceptance is a decision, not evidence: nothing here changes a finding, a band, a
rollup, Where to focus's rules, groups or order, Exploited in range or any count. It
only reads the snapshot's findings and says which of them an acceptance still covers.

A covered finding's key is the record, the finding type (support or likely unsupported)
and the product's release line (the lifecycle line the version matched, "7" for CentOS
7.9), never the finding code: Ends soon turning Support ended stays covered, a patch in
the line keeps it, an upgrade that removes the finding makes it No longer needed, and a
move to another line past end is a new finding nobody accepted. New findings never join.

States are computed from the assessment date, never stored: Active (end date on or after
it, a covered finding present), Ended (end date passed, a covered finding present),
Closed (no covered finding present). Facts only: no reminders, no thresholds.
"""

from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from datetime import date
from itertools import pairwise
from typing import Any, Literal

from tps.domain import focus, policy, report, support_roadmap
from tps.domain.changes import diff
from tps.schemas.acceptances import (
    AcceptableFinding,
    AcceptanceFinding,
    AcceptanceState,
    AcceptanceSummary,
    AcceptedColumn,
    AcceptedRiskPanel,
    AcceptedRiskRow,
    FindingKey,
    HistoryView,
    RiskAcceptanceDraft,
    RowAcceptance,
    StoredAcceptance,
    StoredFinding,
)
from tps.schemas.changesets import ChangePreview, ChangeRequest, FieldDiff, ImpactWarning
from tps.schemas.common import FindingCode
from tps.schemas.report import LATER_KEY, FocusItem, FocusRow
from tps.schemas.snapshot import EvaluatedInstallation, ReportSnapshot

ENDED_KEY = "ended"
ENDED_LABEL = "Ended"
LIKELY = "likely_unsupported"

# What "accepted while …" says (the Where to focus words, D-53).
AS_WORDS: dict[str, str] = {
    FindingCode.SUPPORT_ENDED.value: "Support ended",
    FindingCode.EOL.value: "EOL",
    FindingCode.SUPPORT_ENDS_SOON.value: "Ends soon",
    FindingCode.EXTENDED.value: "Extended",
    LIKELY: "Likely unsupported",
}
FINDING_ORDER = list(FindingCode)

Present = Mapping[FindingKey, AcceptableFinding]
Teams = Mapping[tuple[str, str], str]  # (record kind, record ID) → team ID


# --- Keys and the snapshot's findings ---


def _shown(version: str | None) -> str:
    """major.minor of a version (no leading v), else the version as recorded; blank for none."""
    if not version:
        return ""
    v = version.strip()
    v = v[1:] if v[:1] in {"v", "V"} and v[1:2].isdigit() else v
    line = policy.minor_line(v)
    return f"{line[0]}.{line[1]}" if line else v


def key_text(k: FindingKey) -> str:
    """A stable text form (diff paths, messages): `platform:cent-a/support/centos/7`."""
    return f"{k.record_kind}:{k.record_id}/{k.finding_type}/{k.product_id}/{k.line}"


def teams(snap: ReportSnapshot) -> dict[tuple[str, str], str]:
    """Each record's team, as the snapshot has it (the team filter)."""
    return {
        **{("platform", p.platform_id): p.team_id for p in snap.platforms},
        **{("service", s.service_id): s.team_id for s in snap.services},
    }


def _likely(
    kind: Literal["platform", "service"],
    record_id: str,
    record_name: str,
    team_id: str,
    installations: Sequence[EvaluatedInstallation],
) -> Iterable[AcceptableFinding]:
    names = focus.chart_names(installations)
    for i in focus.likely_unsupported(installations):
        a = i.release_line_activity
        assert a is not None
        yield AcceptableFinding(
            key=FindingKey(
                record_kind=kind,
                record_id=record_id,
                finding_type="likely_unsupported",
                product_id=i.product_id,
                line=a.line,
            ),
            code=LIKELY,
            record_name=record_name,
            team_id=team_id,
            label=f"{i.product_display_name} {_shown(i.recorded_version)}".strip(),
            text=focus.line_sentence(i, names),
            support_ends_band=None,
            support_end_date=None,
        )


def acceptable(snap: ReportSnapshot) -> dict[FindingKey, AcceptableFinding]:
    """Every finding an acceptance can cover, by key: each record's support findings (the
    record pages' findings) and its Likely unsupported versions (D-36). Installations
    sharing a key are one finding, read as the most severe of them."""
    out: dict[FindingKey, AcceptableFinding] = {}
    team = teams(snap)
    names = {
        **{("platform", p.platform_id): p.display_name for p in snap.platforms},
        **{("service", s.service_id): s.display_name for s in snap.services},
    }
    attention = [
        *report.platform_attention(snap.platforms),
        *report.service_attention(snap.services),
    ]
    for item in attention:
        if item.item_type == "software":
            continue
        kind: Literal["platform", "service"] = item.item_type
        ordered = sorted(item.findings, key=lambda f: FINDING_ORDER.index(f.code))
        for f in ordered:
            k = FindingKey(
                record_kind=kind,
                record_id=item.item_id,
                finding_type="support",
                product_id=f.product_id,
                line=f.lifecycle_line or _shown(f.recorded_version),
            )
            if k in out:
                continue
            out[k] = AcceptableFinding(
                key=k,
                code=f.code,
                record_name=names[(kind, item.item_id)],
                team_id=team.get((kind, item.item_id)),
                label=focus.chip_label(f),
                text=focus.finding_sentence(f),
                support_ends_band=f.support_ends_band,
                support_end_date=f.support_end_date,
            )
    for p in snap.platforms:
        for a in _likely("platform", p.platform_id, p.display_name, p.team_id, p.installations):
            out.setdefault(a.key, a)
    for s in snap.services:
        owned = [i for inst in s.instances for i in inst.installations]
        for a in _likely("service", s.service_id, s.display_name, s.team_id, owned):
            out.setdefault(a.key, a)
    return out


def for_records(
    present: Present,
    records: Iterable[tuple[str, str]],
    stored: Sequence[StoredAcceptance],
    on: date,
) -> list[AcceptableFinding]:
    """The findings the asked records can accept (the create steps), in the asked order,
    each naming the acceptances (not Closed) already covering it."""
    covering: dict[FindingKey, list[str]] = {}
    for a in stored:
        if state(a, present, on) == "closed":
            continue
        for f in a.findings:
            covering.setdefault(f.key, []).append(a.name)
    out: list[AcceptableFinding] = []
    for kind, rid in dict.fromkeys(records):
        for k, f in present.items():
            if (k.record_kind, k.record_id) == (kind, rid):
                out.append(f.model_copy(update={"accepted_by": covering.get(k, [])}))
    return out


# --- States and facts ---


def state(a: StoredAcceptance, present: Present, on: date) -> AcceptanceState:
    if not any(f.key in present for f in a.findings):
        return "closed"
    return "active" if a.accepted_until >= on else "ended"


def state_text(s: AcceptanceState, until: date) -> str:
    if s == "active":
        return f"Accepted until {until.isoformat()}"
    if s == "ended":
        return f"Acceptance ended {until.isoformat()}"
    return "Closed"


def renewals(a: StoredAcceptance) -> int:
    """Saves that moved the end date later, counted from the history."""
    ends = [h.accepted_until for h in sorted(a.history, key=lambda h: h.revision)]
    return sum(1 for before, after in pairwise([*ends, a.accepted_until]) if after > before)


def _on_record(f: StoredFinding | AcceptableFinding, name: str) -> str:
    return f"{f.label} on {name}"


def _sentence(f: AcceptableFinding, name: str) -> str:
    """The finding's sentence naming its record: a service's already names its instances."""
    if f.key.record_kind == "platform" and f.key.finding_type == "support":
        return f"{f.text} on {name}"
    return f.text if f.key.record_kind == "service" else f"{name}: {f.text}"


def _accepted_while(s: StoredFinding, now: AcceptableFinding | None) -> str | None:
    if now is None or now.code == s.accepted_as:
        return None
    return f"accepted while {AS_WORDS[str(s.accepted_as)]}"


def summary(a: StoredAcceptance, present: Present, team_of: Teams, on: date) -> AcceptanceSummary:
    s = state(a, present, on)
    here = [f for f in a.findings if f.key in present]
    recs = {(f.key.record_kind, f.key.record_id) for f in a.findings}
    return AcceptanceSummary(
        acceptance_id=a.acceptance_id,
        name=a.name,
        reason=a.reason,
        accepted_until=a.accepted_until,
        state=s,
        text=state_text(s, a.accepted_until),
        finding_count=len(a.findings),
        present_count=len(here),
        no_longer_needed_count=len(a.findings) - len(here),
        record_count=len({(f.key.record_kind, f.key.record_id) for f in here}),
        team_ids=sorted({t for r in recs if (t := team_of.get(r)) is not None}),
        renewals=renewals(a),
        first_accepted=a.created_at.date(),
        created_by=a.created_by,
        updated_by=a.updated_by,
        updated_at=a.updated_at,
        revision=a.revision,
    )


def findings_view(a: StoredAcceptance, present: Present) -> list[AcceptanceFinding]:
    """The editor's Findings tab: present ones first (in saved order), then No longer needed."""
    out: list[AcceptanceFinding] = []
    for f in a.findings:
        now = present.get(f.key)
        name = now.record_name if now else f.record_name
        out.append(
            AcceptanceFinding(
                key=f.key,
                record_name=name,
                label=now.label if now else f.label,
                present=now is not None,
                code=now.code if now else None,
                accepted_as=f.accepted_as,
                text=_sentence(now, name) if now else f"{_on_record(f, name)}: No longer needed",
                accepted_while=_accepted_while(f, now),
            )
        )
    return sorted(out, key=lambda x: not x.present)


def history_view(a: StoredAcceptance) -> list[HistoryView]:
    return [
        HistoryView(
            revision=h.revision,
            accepted_until=h.accepted_until,
            reason=h.reason,
            findings=[_on_record(f, f.record_name) for f in h.findings],
            saved_by=h.saved_by,
            saved_at=h.saved_at,
        )
        for h in sorted(a.history, key=lambda h: h.revision, reverse=True)
    ]


# --- The Manage list ---


def _matches(a: StoredAcceptance, present: Present, q: str) -> bool:
    needle = q.strip().casefold()
    if not needle:
        return True
    texts = [a.name, a.reason, *(f.record_name for f in a.findings), *(f.label for f in a.findings)]
    texts += [p.record_name for f in a.findings if (p := present.get(f.key))]
    return any(needle in t.casefold() for t in texts)


def listing(
    stored: Sequence[StoredAcceptance],
    present: Present,
    team_of: Teams,
    on: date,
    *,
    q: str = "",
    state_filter: AcceptanceState | None = None,
    team_id: str | None = None,
) -> tuple[int, dict[AcceptanceState, int], list[AcceptanceSummary]]:
    """The team's acceptances (those covering any of its records), the count per state
    after the search, and the items after the search and State: Ended, Active, Closed,
    each by end date, then name."""
    rows = [summary(a, present, team_of, on) for a in stored]
    rows = [r for r in rows if team_id is None or team_id in r.team_ids]
    total = len(rows)
    by_id = {a.acceptance_id: a for a in stored}
    rows = [r for r in rows if _matches(by_id[r.acceptance_id], present, q)]
    counts: dict[AcceptanceState, int] = {"active": 0, "ended": 0, "closed": 0}
    for r in rows:
        counts[r.state] += 1
    rows = [r for r in rows if state_filter is None or r.state == state_filter]
    order: list[AcceptanceState] = ["ended", "active", "closed"]
    rows.sort(key=lambda r: (order.index(r.state), r.accepted_until, r.name.casefold()))
    return total, counts, rows


# --- Priorities: the Accepted risk panel and Where to focus's rows ---


def panel(
    stored: Sequence[StoredAcceptance],
    present: Present,
    team_of: Teams,
    on: date,
    *,
    team_id: str | None,
) -> AcceptedRiskPanel:
    """Ended, then the Support roadmap's four quarters from the assessment date's quarter
    (D-94), then later; one row per acceptance not Closed, placed by its end date."""
    qs, _, later_label = support_roadmap.quarters(on)
    rows: list[AcceptedRiskRow] = []
    for a in stored:
        s = summary(a, present, team_of, on)
        if s.state == "closed" or (team_id is not None and team_id not in s.team_ids):
            continue
        if s.state == "ended":
            col = ENDED_KEY
        else:
            n = support_roadmap.place(a.accepted_until, qs)
            col = LATER_KEY if n is None else qs[n].key
        rows.append(
            AcceptedRiskRow(
                acceptance_id=a.acceptance_id,
                name=a.name,
                accepted_until=a.accepted_until,
                state=s.state,
                column_key=col,
                text=s.text,
                present_count=s.present_count,
                record_count=s.record_count,
            )
        )
    rows.sort(key=lambda r: (r.state != "ended", r.accepted_until, r.name.casefold()))
    return AcceptedRiskPanel(
        columns=[
            AcceptedColumn(key=ENDED_KEY, label=ENDED_LABEL),
            *(AcceptedColumn(key=q.key, label=q.label) for q in qs),
            AcceptedColumn(key=LATER_KEY, label=later_label),
        ],
        rows=rows,
        active_count=sum(1 for r in rows if r.state == "active"),
        ended_count=sum(1 for r in rows if r.state == "ended"),
    )


def shown_keys(item: FocusItem, present: Present) -> set[FindingKey]:
    """The keys of the findings a record's row shows: its rules' support findings and the
    Likely unsupported versions they cite."""
    kind, rid = item.item_type, item.item_id
    lines = {v for s in item.suggestions for v in s.lines}
    support = {
        (f.product_id, f.lifecycle_line or _shown(f.recorded_version))
        for s in item.suggestions
        for f in s.findings
    }
    out: set[FindingKey] = set()
    for k, f in present.items():
        if (k.record_kind, k.record_id) != (kind, rid):
            continue
        if k.finding_type == "support" and (k.product_id, k.line) in support:
            out.add(k)
        elif k.finding_type == "likely_unsupported" and f.text in lines:
            out.add(k)
    return out


def row_acceptances(
    row: FocusRow,
    items: Mapping[tuple[str, str], FocusItem],
    stored: Sequence[StoredAcceptance],
    present: Present,
    on: date,
) -> list[RowAcceptance]:
    """The acceptances (not Closed) covering a finding the row shows, on the row or any
    folded member; by end date, then name. Display only: the row's place stays."""
    ids = [m.item_id for m in row.members] or [row.item_id]
    shown: dict[FindingKey, str] = {}
    for rid in ids:
        item = items.get((row.item_type, rid))
        if item is not None:
            for k in shown_keys(item, present):
                shown[k] = rid
    out: list[RowAcceptance] = []
    for a in stored:
        s = state(a, present, on)
        if s == "closed":
            continue
        here = [f for f in a.findings if f.key in shown]
        if not here:
            continue
        covered = list(
            dict.fromkeys(
                f"{present[f.key].label} ({w})"
                if (w := _accepted_while(f, present[f.key]))
                else present[f.key].label
                for f in here
            )
        )
        others = [
            _on_record(p, p.record_name)
            for f in a.findings
            if f.key not in shown and (p := present.get(f.key))
        ]
        out.append(
            RowAcceptance(
                acceptance_id=a.acceptance_id,
                name=a.name,
                reason=a.reason,
                accepted_until=a.accepted_until,
                state=s,
                text=state_text(s, a.accepted_until),
                created_by=a.created_by,
                updated_by=a.updated_by,
                renewals=renewals(a),
                first_accepted=a.created_at.date(),
                record_ids=list(dict.fromkeys(shown[f.key] for f in here)),
                covered=covered,
                others=others,
            )
        )
    return sorted(out, key=lambda r: (r.accepted_until, r.name.casefold()))


# --- Preview → save (D-4) ---


@dataclass(frozen=True)
class Evaluation:
    preview: ChangePreview
    draft: RiskAcceptanceDraft | None  # None for a removal
    findings: list[StoredFinding]  # what save writes (empty for a removal)


def _dump(
    draft: RiskAcceptanceDraft | StoredAcceptance | None, names: Mapping[FindingKey, str]
) -> dict[str, Any]:
    if draft is None:
        return {}
    keys = [f.key if isinstance(f, StoredFinding) else f for f in draft.findings]
    return {
        "acceptance_id": draft.acceptance_id,
        "name": draft.name,
        "reason": draft.reason,
        "accepted_until": draft.accepted_until.isoformat(),
        "findings": [
            {"finding_key": key_text(k), "finding": names.get(k, key_text(k))} for k in keys
        ],
    }


def _block(code: str, message: str, affected: Iterable[str] = ()) -> ImpactWarning:
    return ImpactWarning(
        code=code, severity="blocking", message=message, affected_ids=list(affected)
    )


def _names(current: StoredAcceptance | None, present: Present) -> dict[FindingKey, str]:
    out = {f.key: _on_record(f, f.record_name) for f in (current.findings if current else [])}
    out.update({k: _on_record(f, f.record_name) for k, f in present.items()})
    return out


def _listed(names: Sequence[str]) -> str:
    return "; ".join(names)


def evaluate(
    req: ChangeRequest,
    current: StoredAcceptance | None,
    present: Present,
    on: date,
    *,
    taken: bool = False,
    others: Sequence[StoredAcceptance] = (),
) -> Evaluation:
    """The preview for creating, editing or removing an acceptance. Blocks: an end date
    not after the assessment date, a newly ticked finding not in the snapshot, no
    findings, a finding twice, the ID rules. Warns: an unticked (or removed) finding still
    present becomes unaccepted. Notes: a ticked finding another acceptance also covers.
    Raises `pydantic.ValidationError` on a bad payload."""
    names = _names(current, present)

    def preview_of(diffs: list[FieldDiff], impacts: list[ImpactWarning]) -> ChangePreview:
        return ChangePreview(
            target_type="risk_acceptance",
            target_id=req.target_id,
            operation=req.operation,
            base_revision=req.base_revision,
            diffs=diffs,
            impacts=impacts,
        )

    if req.operation == "remove":
        impacts: list[ImpactWarning] = []
        still = [f.key for f in current.findings if f.key in present] if current else []
        if still:
            impacts.append(_unaccepted(still, names))
        return Evaluation(preview_of(diff(_dump(current, names), {}), impacts), None, [])

    proposed = RiskAcceptanceDraft.model_validate(req.payload)
    impacts = []
    if proposed.acceptance_id != req.target_id:
        impacts.append(
            _block(
                "id_mismatch",
                "IDs are locked after the first save."
                if current is not None
                else "The payload ID must match the target ID.",
                [req.target_id, proposed.acceptance_id],
            )
        )
    if current is None and taken:
        impacts.append(_block("id_taken", "This ID is already in use.", [req.target_id]))
    if proposed.accepted_until <= on:
        impacts.append(
            _block(
                "end_date_not_after_assessment",
                f"The end date must be after the assessment date ({on.isoformat()}).",
            )
        )
    keys = proposed.findings
    if not keys:
        impacts.append(_block("no_findings", "Tick at least one finding to accept."))
    twice = [k for k in dict.fromkeys(keys) if keys.count(k) > 1]
    if twice:
        impacts.append(
            _block(
                "finding_twice",
                f"Listed more than once: {_listed([names.get(k, key_text(k)) for k in twice])}.",
                [key_text(k) for k in twice],
            )
        )
    before = {f.key: f for f in current.findings} if current else {}
    added = [k for k in dict.fromkeys(keys) if k not in before]
    missing = [k for k in added if k not in present]
    if missing:
        impacts.append(
            _block(
                "finding_not_in_snapshot",
                "Not a finding in the report now, so it cannot be accepted: "
                f"{_listed([key_text(k) for k in missing])}.",
                [key_text(k) for k in missing],
            )
        )
    dropped = [k for k in before if k not in keys and k in present]
    if dropped:
        impacts.append(_unaccepted(dropped, names))
    also = _also_covered([k for k in added if k in present], others, present, on, req.target_id)
    if also:
        impacts.append(
            ImpactWarning(
                code="finding_also_accepted",
                severity="info",
                message="Also covered by another acceptance: "
                + _listed([f"{names[k]} ({', '.join(by)})" for k, by in also.items()])
                + ".",
                affected_ids=[key_text(k) for k in also],
            )
        )

    findings: list[StoredFinding] = []
    for k in dict.fromkeys(keys):
        now = present.get(k)
        kept = before.get(k)
        if kept is not None:
            findings.append(
                kept.model_copy(update={"record_name": now.record_name, "label": now.label})
                if now
                else kept
            )
        elif now is not None:
            findings.append(
                StoredFinding(
                    key=k, accepted_as=now.code, record_name=now.record_name, label=now.label
                )
            )
    preview = preview_of(diff(_dump(current, names), _dump(proposed, names)), impacts)
    return Evaluation(preview, proposed, findings)


def _unaccepted(keys: Sequence[FindingKey], names: Mapping[FindingKey, str]) -> ImpactWarning:
    n = len(keys)
    return ImpactWarning(
        code="finding_unaccepted",
        severity="warning",
        message=f"{n} finding{'' if n == 1 else 's'} will no longer be accepted: "
        f"{_listed([names.get(k, key_text(k)) for k in keys])}.",
        affected_ids=[key_text(k) for k in keys],
    )


def _also_covered(
    keys: Sequence[FindingKey],
    others: Sequence[StoredAcceptance],
    present: Present,
    on: date,
    target_id: str,
) -> dict[FindingKey, list[str]]:
    out: dict[FindingKey, list[str]] = {}
    for a in others:
        if a.acceptance_id == target_id or state(a, present, on) == "closed":
            continue
        for f in a.findings:
            if f.key in keys:
                out.setdefault(f.key, []).append(a.name)
    return out
