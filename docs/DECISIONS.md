# Decisions Needed

Each item is an [AI]-origin assumption, an open question, or a conflict between the current `CLAUDE.md`/rules/schemas and stated requirements. Record the answer inline and mark the item **Decided**. Nothing here should be built until it's decided.

## A. Foundations (block the build plan)

**D-1 Audiences & access.** Who uses TPS, and do the three legacy audience views (Director of Ops, CTO, Technical Manager) carry over? Is there more than one editor? Is authentication required?
- Affects whether auth, optimistic concurrency (`revision`/`fingerprint`, 409 conflicts) and audit fields (`created_by`/`updated_by`) are needed now. All of these came from the AI, not the user.

**D-2 App shape & stack.** The legacy app was a Python generator plus an embedded-JS editor that worked from YAML/JSON files. The current plan (FastAPI + React + SQLite→PostgreSQL 17 + containers) was never stated by the user. Options:
- (a) Web app with a DB (current plan).
- (b) A lighter local app or generator that keeps YAML files in git as the source of truth.

  Pick one. Then decide where it runs: a local machine, a shared server, or containers.

**D-3 Storage of authored inventory.** Is it a DB or YAML files in git? If a DB, a committed `data/dev_seed.db` binary will cause merge conflicts. Prefer generating the seed from fixtures.

**D-4 Change review model.** The user asked for "review changes, then save", with a removal preview. The current rule 4 adds draft changesets stored server-side, revision checks and atomic apply. Is a client-side diff preview before save enough?

## B. Conflicts with current rules/schemas

**D-5 Lifecycle vs. runway are two displays.**
- Legacy behavior: *Lifecycle* can fall back to the recorded support status, while *Support ends* shows Gray.
- `classify_runway` merges the two: `is_supported=False` gives Red, and when there is no date it gives Gray even if the product is supported.
- Proposal: split them into a **lifecycle status** (Supported / Maintenance / Extended / EOL / Unknown) and a **runway band** based on dates only.
- Also undefined: what happens when `is_supported=False` but the EOL date is in the future?

**D-6 Offline report.**
- Legacy produced standalone HTML **and Markdown**. Is Markdown still wanted?
- Should the offline HTML be the full interactive Overview (tabs, filters, pagination), or a read-only summary?
- The rebuild control belongs to the live app only.

**D-7 Version currency needs its own band.** The spec defines Amber/Green/Gray for currency. The snapshot only has `update_available`. Add a separate `CurrencyBand`; it must never be combined with runway.

**D-8 Assessment scales.** The schema uses one generic `high/medium/low/unknown` scale. Documentation uses Not assessed / None / Basic / Operational / Complete and current. Define a scale for each dimension:
- business criticality
- observability
- staff proficiency
- change difficulty
- single point of failure

**D-9 Badge labels.** `ui-design-system.md` requires spelled-out labels ("Red — Expired"). The user chose compact dot/count badges with lifecycle explanations (EOL, Maintenance, Extended) and tooltips. Rewrite the rule to match. Accessibility can still be met with text in tooltips and aria labels.

**D-10 Jira attribution level.**
- The rule says *service/platform boundary only*, but legacy accepts instance attribution "where available".
- Open: should TPS attribute to instances? If so, through which Jira field or convention?
- Deduplicating per ticket across shared components means **ticket-level** records must be stored (ticket key, work type, drivers, participants, component). The current `JiraWorkSummary` only stores counts.

**D-11 Missing inventory fields** that the spec needs but the schemas don't have:
- platform category (physical/vm/cluster/managed/appliance/other)
- display name on a deployment
- runtime dependencies beneath a component
- lifecycle phase on evidence
- Jira drivers

  Also, `local_notes` on installations conflicts with the removed instance-notes UI. Drop it?

**D-12 Shared profile edits.** Legacy split off a separate profile automatically when an edit was instance-specific. The rule requires an explicit choice between "update all" and "isolate". Which one?

**D-13 Python version.** `CLAUDE.md` says 3.14, `pyproject.toml` says `>=3.13`, and the local machine has 3.9.6. Pin one.

## C. Open product questions

**D-14 Staffing.** Should TPS ever estimate capacity or headcount? Legacy explicitly disclaimed this, and the current CLAUDE.md forbids it. Confirm it stays out.

**D-15 "Staff able to support".** Is this the explicit `staff_proficiency` assessment for each service or platform, or a list of individual people with their own proficiency? Participation alone isn't enough.

**D-16 K3s/RKE2 N/N−1/N−2 rule.** The user supplied this rule. Should it override upstream dates and vendor tables, or only apply when no dated evidence exists?

**D-17 Legacy migration.** Is importing the legacy YAML required, and does any legacy format need to be kept? The prior AI flagged that agreeing to rebuild doesn't settle this.

**D-18 [AI] prioritization outputs.** The prior AI suggested prioritization outputs for automation, documentation, knowledge sharing, and maintenance-vs-delivery. The user never confirmed these, but the current CLAUDE.md "Purpose" includes them. Keep or drop?

**D-19 Test workflow.** In the prior tool the user asked to "leave tests for me". Should Claude run tests in TPS?
