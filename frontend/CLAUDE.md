# Frontend Guidelines (`frontend/`)

## Presentation & State Rules
- **Zero Policy Duplication:** Do not implement date-window calculations, `RunwayBand` classification, or risk ranking in TypeScript. Render `runway_band` and order rows using the backend-computed `sort_key`.
- **View State Persistence:** Preserve active tab/section, search filters, sort column, expanded rows, and scroll position in URL query params / `sessionStorage` (`usePreservedViewState`) across draft saves and report refreshes.
- **Help & Tooltips:** Whenever domain rules, provenance labels, or `RunwayBand` definitions change, update the corresponding inline help tooltips in the same PR.
