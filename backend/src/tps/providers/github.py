"""GitHub releases → release evidence (drafts skipped, pre-releases flagged).

When the API quota is used up, `github:` sources fall back to the repository's releases
feed (outside the API quota, D-33). The feed lists only recent releases, so the K3s/RKE2
channel sources keep the API.
"""

import xml.etree.ElementTree as ET
from datetime import UTC, datetime
from urllib.parse import unquote

from tps.config import get_settings
from tps.domain import currency, versions
from tps.providers.base import Http, HttpStatusError, ProviderError, parse_date
from tps.schemas.common import EvidenceProvider, label
from tps.schemas.evidence import ReleaseEvidence

API = "https://api.github.com"
SITE = "https://github.com"
FEED_PROVIDER_NAME = currency.FEED_PROVIDER_NAME
_ATOM = "{http://www.w3.org/2005/Atom}"
PER_PAGE = 100
MAX_PAGES = 5


def _headers() -> dict[str, str]:
    h = {"Accept": "application/vnd.github+json", "X-GitHub-Api-Version": "2022-11-28"}
    token = get_settings().github_token
    if token:
        h["Authorization"] = f"Bearer {token}"
    return h


def _rate_limited(exc: HttpStatusError, repo: str) -> ProviderError | None:
    """GitHub answers 403/429 with `x-ratelimit-remaining: 0` once the quota is used."""
    if exc.status_code not in (403, 429) or exc.headers.get("x-ratelimit-remaining") != "0":
        return None
    reset = exc.headers.get("x-ratelimit-reset", "")
    when = (
        f" until {datetime.fromtimestamp(int(reset), UTC):%Y-%m-%d %H:%M} UTC"
        if reset.isdigit()
        else ""
    )
    hint = (
        "the configured GITHUB_TOKEN has no requests left"
        if get_settings().github_token
        else "set GITHUB_TOKEN to raise the limit from 60 to 5,000 requests an hour"
    )
    return ProviderError(f"GitHub {repo}: API rate limit reached{when}; {hint}.")


async def feed_releases(
    http: Http, product_id: str, repo: str, now: datetime
) -> list[ReleaseEvidence]:
    """Recent releases from `releases.atom`. The feed has no pre-release flag, so a
    `-suffix` version counts as a pre-release."""
    url = f"{SITE}/{repo}/releases.atom"
    try:
        root = ET.fromstring(await http.text(url))
    except ET.ParseError as exc:
        raise ProviderError(f"{url}: not an Atom feed") from exc
    marker = f"/{repo}/releases/tag/".casefold()
    out: list[ReleaseEvidence] = []
    for entry in root.iter(f"{_ATOM}entry"):
        link = entry.find(f"{_ATOM}link")
        href = link.get("href", "") if link is not None else ""
        at = href.casefold().find(marker)
        if at < 0:
            continue
        tag = unquote(href[at + len(marker) :])
        if not tag:
            continue
        parsed = versions.parse(tag)
        out.append(
            ReleaseEvidence(
                product_id=product_id,
                version=tag,
                released_on=parse_date(entry.findtext(f"{_ATOM}updated")),
                prerelease=bool(parsed and parsed.prerelease),
                provider_name=FEED_PROVIDER_NAME,
                source_url=href,
                retrieved_at=now,
            )
        )
    return out


async def releases(
    http: Http,
    product_id: str,
    repo: str,
    now: datetime,
    *,
    provider: str | None = None,
    feed_fallback: bool = False,
) -> list[ReleaseEvidence]:
    out: list[ReleaseEvidence] = []
    for page in range(1, MAX_PAGES + 1):
        try:
            data = await http.json(
                f"{API}/repos/{repo}/releases?per_page={PER_PAGE}&page={page}", _headers()
            )
        except HttpStatusError as exc:
            limited = _rate_limited(exc, repo)
            if limited is None:
                raise
            if not feed_fallback:
                raise limited from exc
            try:
                return await feed_releases(http, product_id, repo, now)
            except ProviderError as feed_exc:
                raise ProviderError(f"{limited} The releases feed failed too: {feed_exc}") from exc
        if not isinstance(data, list):
            raise ProviderError(f"GitHub {repo}: unexpected response")
        for rel in data:
            if not isinstance(rel, dict) or rel.get("draft"):
                continue
            tag = rel.get("tag_name")
            if not isinstance(tag, str) or not tag:
                continue
            out.append(
                ReleaseEvidence(
                    product_id=product_id,
                    version=tag,
                    released_on=parse_date(rel.get("published_at") or rel.get("created_at")),
                    prerelease=bool(rel.get("prerelease")),
                    provider_name=provider or label(EvidenceProvider.GITHUB),
                    source_url=rel.get("html_url"),
                    retrieved_at=now,
                )
            )
        if len(data) < PER_PAGE:
            break
    return out
