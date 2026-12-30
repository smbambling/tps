"""DB fixtures: a `tps_test` database on the compose Postgres, migrated once per run.

Each test runs inside an outer transaction that is rolled back; services' own
commit/rollback calls operate on savepoints. Pure tests never touch these fixtures.
"""

from collections.abc import Iterator
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import Engine, create_engine, text
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session

import tps
from tps.config import get_settings

TEST_DB = "tps_test"
ALEMBIC_INI = Path(tps.__file__).resolve().parents[2] / "alembic.ini"


@pytest.fixture(scope="session")
def db_engine(monkeypatch_session) -> Iterator[Engine]:
    base = make_url(get_settings().database_url)
    admin = create_engine(base.set(database="postgres"), isolation_level="AUTOCOMMIT")
    with admin.connect() as conn:
        conn.execute(text(f"DROP DATABASE IF EXISTS {TEST_DB} WITH (FORCE)"))
        conn.execute(text(f"CREATE DATABASE {TEST_DB}"))
    admin.dispose()

    url = base.set(database=TEST_DB).render_as_string(hide_password=False)
    monkeypatch_session.setenv("DATABASE_URL", url)
    get_settings.cache_clear()
    command.upgrade(Config(str(ALEMBIC_INI)), "head")

    engine = create_engine(url)
    yield engine
    engine.dispose()
    get_settings.cache_clear()


@pytest.fixture(scope="session")
def monkeypatch_session() -> Iterator[pytest.MonkeyPatch]:
    mp = pytest.MonkeyPatch()
    yield mp
    mp.undo()


@pytest.fixture
def db(db_engine: Engine) -> Iterator[Session]:
    with db_engine.connect() as conn:
        outer = conn.begin()
        session = Session(
            bind=conn, join_transaction_mode="create_savepoint", expire_on_commit=False
        )
        try:
            yield session
        finally:
            session.close()
            outer.rollback()


@pytest.fixture
def client(db: Session) -> Iterator[TestClient]:
    from tps.db.session import get_session
    from tps.main import app

    app.dependency_overrides[get_session] = lambda: db
    try:
        yield TestClient(app)
    finally:
        app.dependency_overrides.clear()


@pytest.fixture
def save(db: Session):
    """Save a record through the real service flow; returns the SaveResult."""
    from tps.auth import get_current_user
    from tps.schemas.changesets import ChangeRequest
    from tps.services import changes

    def _save(target_type, target_id, payload=None, *, base=0, op="upsert", choices=()):
        req = ChangeRequest(
            target_type=target_type,
            target_id=target_id,
            operation=op,
            base_revision=base,
            payload=payload or {},
            shared_profile_choices=list(choices),
        )
        return changes.save(db, req, get_current_user())

    return _save


@pytest.fixture
def seeded(save):
    """A team, two products, two platforms and a two-instance service sharing a profile."""
    save("team", "ops", {"team_id": "ops", "display_name": "Ops"})
    for pid, name in (("postgresql", "PostgreSQL"), ("nginx", "nginx")):
        save(
            "software_product",
            pid,
            {"product_id": pid, "display_name": name, "purpose": "x"},
        )
    for pid in ("sea-vm", "iad-vm"):
        save(
            "platform",
            pid,
            {
                "platform_id": pid,
                "display_name": pid.upper(),
                "category": "vm",
                "platform_model": "layered",
                "team_id": "ops",
            },
        )
    save("service", "irrd", SERVICE)
    return save


SERVICE = {
    "service_id": "irrd",
    "display_name": "IRRD",
    "team_id": "ops",
    "component_profiles": [
        {
            "profile_id": "shared",
            "display_name": "Shared",
            "installations": [
                {
                    "installation_id": "db",
                    "product_id": "postgresql",
                    "recorded_version": "15.2",
                },
                {
                    "installation_id": "web",
                    "product_id": "nginx",
                    "recorded_version": "1.24",
                },
            ],
        }
    ],
    "instances": [
        {
            "instance_id": "irrd-sea-instance",
            "display_name": "IRRD SEA",
            "hosting_platform_id": "sea-vm",
            "component_profile_id": "shared",
        },
        {
            "instance_id": "irrd-iad-instance",
            "display_name": "IRRD IAD",
            "hosting_platform_id": "iad-vm",
            "component_profile_id": "shared",
        },
    ],
}


@pytest.fixture
def service_payload() -> dict:
    import copy

    return copy.deepcopy(SERVICE)
