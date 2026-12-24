# UI & Diff Design Standards

- **Clean Operational Aesthetics:** Prioritize high-contrast, scannable data tables with generous cell padding, tabular numerals (`tabular-nums`) for dates/versions/counts, and restrained neutral surfaces. Avoid decorative gradients, oversized hero banners, or generic card clutter.
- **Accessible Status Badges:** Always pair semantic colors with explicit text labels (`Red — Expired`, `Amber — <= 6 Mo`, `Green — Supported`, `Gray — Unknown/Stale`). Never rely on color alone.
- **Pre-Apply Diff Confirmation:** Every inventory mutation must open `ChangesetReview` showing structured `FieldDiff` rows (`Path`, `Current`, `Proposed`) and `ImpactWarning` banners (such as shared profile impact or chart staleness) before calling `POST /api/v1/changesets/{id}/apply`.
- **Explicit Helm Adoption UI:** Separate newly discovered chart candidates from existing unowned software installations. Require explicit checkboxes per component and display `VersionProvenance` badges (`chart-default`, `helm-values`, `helm-manifest`, `manual`).
