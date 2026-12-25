# Frontend (`frontend/`)

- **No policy logic:**
  - Never calculate bands, dates, ranking, or suggestions in TypeScript.
  - Render the backend's `runway_band`, `lifecycle_status`, and `currency_band`, and order rows by its `sort_key`.
  - Plain column sorting (e.g. by name or ticket count) is fine.
- **View state:**
  - Keep the active tab/section, filters, sort, expanded rows, and scroll position in URL params and `sessionStorage` (`usePreservedViewState`).
  - This state must survive saves and rebuilds.
- **Conflicts:** on a `409`, show "This record changed. Reload it." and never overwrite silently.
- **Tooltips:** when a domain rule or label changes, update its tooltip in the same change.
