---
paths:
  - "frontend/**"
---
# UI Standards

- **Tables:** dense and scannable, with `tabular-nums` for dates, versions, and counts. Avoid:
  - horizontal scrolling and cell wrapping where possible
  - repeated headers
  - row subtext
  - decorative gradients, hero banners, and card clutter
- **Badges:**
  - Compact dot/count badges with short lifecycle text (EOL, Maintenance, Extended).
  - Explanations go in column tooltips, plus an aria-label. No separate legend.
  - Never rely on color alone.
- **Version column:** shows the update indicator inline (`15.2 → 15.20`). There is no separate update column.
- **Software rows:** show only the most-at-risk version, with no "+N" count.
- **Needs attention:** each tab gets its own paginated section; never repeat the same finding.
- **Edit preview:**
  - Every save opens a review showing `Path | Current | Proposed` rows plus impact warnings.
  - Removal lives under *More actions*, next to *Review changes*.
- **Helm:**
  - Configure components inside the chart installation.
  - Show discovered candidates apart from existing independent installations.
  - Each candidate needs an explicit checkbox and a provenance badge.
