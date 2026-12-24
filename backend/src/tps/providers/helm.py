"""Helm repository `index.yaml` → chart version releases, and the exact chart archive
(HTTP(S) repositories only; no OCI)."""

from datetime import datetime
from urllib.parse import urljoin

import yaml

from tps.providers.base import Http, ProviderError, parse_date
from tps.schemas.common import EvidenceProvider, label
from tps.schemas.evidence import ReleaseEvidence


async def releases(
    http: Http, product_id: str, repo_url: str, chart: str, now: datetime
) -> list[ReleaseEvidence]:
    if not repo_url.startswith(("https://", "http://")):
        raise ProviderError(f"Only HTTP(S) chart repositories are supported ({repo_url})")
    url = f"{repo_url.rstrip('/')}/index.yaml"
    try:
        index = yaml.safe_load(await http.text(url))
    except yaml.YAMLError as exc:
        raise ProviderError(f"{url}: not a Helm index") from exc
    entries = index.get("entries") if isinstance(index, dict) else None
    if not isinstance(entries, dict):
        raise ProviderError(f"{url}: not a Helm index")
    versions = entries.get(chart)
    if not isinstance(versions, list):
        raise ProviderError(f"Chart {chart!r} is not in {url}")
    out = []
    for v in versions:
        version = v.get("version") if isinstance(v, dict) else None
        if not isinstance(version, str) or not version:
            continue
        created = v.get("created")
        out.append(
            ReleaseEvidence(
                product_id=product_id,
                version=version,
                released_on=parse_date(created if isinstance(created, str) else str(created or "")),
                provider_name=label(EvidenceProvider.HELM),
                source_url=url,
                retrieved_at=now,
            )
        )
    return out


MAX_ARCHIVE_BYTES = 20 * 1024 * 1024


async def fetch_chart_archive(
    http: Http, repo_url: str, chart: str, version: str
) -> tuple[str, bytes]:
    """The exact chart archive for `chart` `version`: (archive URL, .tgz bytes)."""
    if not repo_url.startswith(("https://", "http://")):
        raise ProviderError(f"Only HTTP(S) chart repositories are supported ({repo_url})")
    base = f"{repo_url.rstrip('/')}/"
    index_url = urljoin(base, "index.yaml")
    try:
        index = yaml.safe_load(await http.text(index_url))
    except yaml.YAMLError as exc:
        raise ProviderError(f"{index_url}: not a Helm index") from exc
    entries = index.get("entries") if isinstance(index, dict) else None
    versions = entries.get(chart) if isinstance(entries, dict) else None
    if not isinstance(versions, list):
        raise ProviderError(f"Chart {chart!r} is not in {index_url}")
    entry = next(
        (v for v in versions if isinstance(v, dict) and str(v.get("version")) == version), None
    )
    if entry is None:
        raise ProviderError(f"Chart {chart} {version} is not in {index_url}")
    urls = entry.get("urls")
    if not isinstance(urls, list) or not urls or not isinstance(urls[0], str):
        raise ProviderError(f"Chart {chart} {version} has no archive URL in {index_url}")
    archive_url = urljoin(base, urls[0])
    if not archive_url.startswith(("https://", "http://")):
        raise ProviderError(f"Only HTTP(S) chart archives are supported ({archive_url})")
    resp = await http.get(archive_url)
    if len(resp.content) > MAX_ARCHIVE_BYTES:
        raise ProviderError(f"{archive_url}: archive is larger than 20 MB")
    return archive_url, resp.content
