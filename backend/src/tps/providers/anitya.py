"""Anitya (release-monitoring.org, public API v2, no key) (D-34): versions with dates and
pre-release flags; no support dates. Always pinned by project ID at refresh; the name
search only feeds Find sources and advisories."""

from datetime import datetime
from typing import Any
from urllib.parse import quote

from tps.domain.sources import AnityaProject
from tps.providers.base import Http, HttpStatusError, ProviderError, parse_date
from tps.schemas.common import EvidenceProvider, label
from tps.schemas.evidence import ReleaseEvidence

API = "https://release-monitoring.org/api/v2"
SITE = "https://release-monitoring.org/project"


def page_url(project_id: str) -> str:
    return f"{SITE}/{project_id}/"


async def releases(
    http: Http, product_id: str, project_id: str, now: datetime
) -> list[ReleaseEvidence]:
    try:
        data = await http.json(f"{API}/versions/?project_id={quote(project_id)}")
    except HttpStatusError as exc:
        if exc.status_code == 404:
            raise ProviderError(f"release-monitoring.org has no project {project_id}") from exc
        raise
    details = data.get("version_details") if isinstance(data, dict) else None
    if not isinstance(details, list):
        raise ProviderError(f"release-monitoring.org project {project_id}: unexpected response")
    out: list[ReleaseEvidence] = []
    for v in details:
        if not isinstance(v, dict) or not isinstance(v.get("version"), str) or not v["version"]:
            continue
        out.append(
            ReleaseEvidence(
                product_id=product_id,
                version=v["version"],
                released_on=parse_date(v.get("created_on")),
                prerelease=v.get("pre_release") is True,
                provider_name=label(EvidenceProvider.ANITYA),
                source_url=page_url(project_id),
                retrieved_at=now,
            )
        )
    return out


def _str(value: Any) -> str | None:
    return value if isinstance(value, str) and value else None


async def search(http: Http, name: str) -> list[AnityaProject]:
    """Projects with exactly this name (any ecosystem)."""
    data = await http.json(f"{API}/projects/?name={quote(name)}&items_per_page=20")
    items = data.get("items") if isinstance(data, dict) else None
    out: list[AnityaProject] = []
    for p in items if isinstance(items, list) else []:
        if not isinstance(p, dict) or not isinstance(p.get("id"), int):
            continue
        out.append(
            AnityaProject(
                project_id=p["id"],
                name=_str(p.get("name")) or name,
                homepage=_str(p.get("homepage")),
                backend=_str(p.get("backend")),
                ecosystem=_str(p.get("ecosystem")),
                version=_str(p.get("version")),
                version_url=_str(p.get("version_url")),
            )
        )
    return out
