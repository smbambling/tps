# Domain Invariants

## Evidence Independence
Never conflate separate evidence dimensions in schemas, queries, or UI:
- **Lifecycle status (`is_supported`, `eol_date`):** Upstream support state. An available update never proves EOL or a security vulnerability.
- **Support runway (`RunwayBand`):** Calendar-month urgency (`Red`: ended before `assessment_date`; `Amber`: ends on `assessment_date` or within 6 calendar months; `Green`: strictly > 6 calendar months; `Gray`: stale or insufficient evidence).
- **Version/Chart currency:** Newer release availability within configured `ComparisonScope` (`same-line` vs `latest-stable`).
- **Operational assessments:** Explicit fields (`business_criticality`, `observability_coverage`, `documentation_coverage`, `staff_proficiency`, `change_difficulty`). Missing data must remain `unknown` / `None`, never defaulted to `false` or `0`.
- **Jira participation:** Attributed and deduplicated at the `Service` or `Platform` boundary only—never multiplied per installed component. Keep `feature_count`, `maintenance_count`, and `unplanned_count` separate.

## Identity, Profiles & Safe Removals
- `product_id` and `team_id` are immutable keys; resolve display names dynamically.
- Deleting a `Team` reassigns linked platforms/services to `unassigned`.
- Deleting a `Platform` still referenced by any `Deployment` must be blocked with a validation error.
- Deleting inventory records must never implicitly delete historical `JiraWorkSummary` rows or `SoftwareProduct` catalog definitions.
- When editing a `ComponentProfile` shared by multiple deployments, require explicit user choice to either update all linked deployments (with `ImpactWarning`) or isolate/clone a new profile for the target deployment.

## Helm Discovery & Provenance
- Discovery (`domain/helm_discovery.py`) is strictly read-only: inspect requested chart archives, packaged subcharts, or uploaded values/manifests without executing templates/hooks or connecting to clusters. Discard raw uploaded documents after parsing.
- Adding a `ChartInstallation` creates zero `SoftwareInstallation` rows and never auto-adopts existing independent installations. Users must explicitly select candidates to create or move.
- Track `VersionProvenance` (`manual`, `chart-default`, `helm-values`, `helm-manifest`) and `EvidenceValidity` (`valid`, `stale-chart-context`, `unverified`).
- Changing `chart_version` or `repo_url_override` on a `ChartInstallation` automatically marks all owned `SoftwareInstallation` rows as `stale-chart-context` until rediscovered or manually confirmed.
