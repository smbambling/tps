"""GitLab releases (gitlab.com or `GITLAB_URL`) → release evidence."""

from datetime import datetime
from urllib.parse import quote

from tps.config import get_settings
from tps.providers.base import Http, ProviderError, parse_date
from tps.schemas.common import EvidenceProvider, label
from tps.schemas.evidence import ReleaseEvidence

PER_PAGE = 100
MAX_PAGES = 5


async def releases(http: Http, product_id: str, path: str, now: datetime) -> list[ReleaseEvidence]:
    settings = get_settings()
    base = settings.gitlab_url.rstrip("/")
    headers = {"PRIVATE-TOKEN": settings.gitlab_token} if settings.gitlab_token else {}
    project = quote(path, safe="")
    out: list[ReleaseEvidence] = []
    for page in range(1, MAX_PAGES + 1):
        data = await http.json(
            f"{base}/api/v4/projects/{project}/releases?per_page={PER_PAGE}&page={page}", headers
        )
        if not isinstance(data, list):
            raise ProviderError(f"GitLab {path}: unexpected response")
        for rel in data:
            tag = rel.get("tag_name") if isinstance(rel, dict) else None
            if not isinstance(tag, str) or not tag:
                continue
            links = rel.get("_links") or {}
            out.append(
                ReleaseEvidence(
                    product_id=product_id,
                    version=tag,
                    released_on=parse_date(rel.get("released_at")),
                    prerelease=bool(rel.get("upcoming_release")),
                    provider_name=label(EvidenceProvider.GITLAB),
                    source_url=links.get("self") if isinstance(links, dict) else None,
                    retrieved_at=now,
                )
            )
        if len(data) < PER_PAGE:
            break
    return out
