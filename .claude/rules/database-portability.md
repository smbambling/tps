# SQLite <-> PostgreSQL Portability & Concurrency

- **ORM Only:** Use SQLAlchemy 2.0 query constructs exclusively. Zero raw SQL strings in application code.
- **Portable Column Types:** Use generic SQLAlchemy `JSON` types instead of Postgres-only `JSONB` operators in `WHERE` clauses so all queries execute identically on SQLite and PostgreSQL.
- **Optimistic Concurrency:** Every mutable inventory aggregate (`Team`, `SoftwareProduct`, `Platform`, `Service`) stores an integer `revision` and SHA-256 `fingerprint`. `changeset_service.apply_changeset` must verify `base_revision == current.revision` and raise HTTP `409 Conflict` if stale.
- **Local Git Sharing:** Commit `data/dev_seed.db` (built by `backend/scripts/seed_dev_db.py`) so teammates can clone and test immediately. Keep runtime `local.db`, `local.db-wal`, and `local.db-shm` in `.gitignore`.
