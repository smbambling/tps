"""GitHub releases → release evidence (drafts skipped, pre-releases flagged)."""

from datetime import UTC, datetime

from tps.config import get_settings
from tps.providers.base import Http, HttpStatusError, ProviderError, parse_date
from tps.schemas.common import EvidenceProvider, label
from tps.schemas.evidence import ReleaseEvidence

API = "https://api.github.com"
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


async def releases(
    http: Http, product_id: str, repo: str, now: datetime, *, provider: str | None = None
) -> list[ReleaseEvidence]:
    out: list[ReleaseEvidence] = []
    for page in range(1, MAX_PAGES + 1):
        try:
            data = await http.json(
                f"{API}/repos/{repo}/releases?per_page={PER_PAGE}&page={page}", _headers()
            )
        except HttpStatusError as exc:
            raise (_rate_limited(exc, repo) or exc) from exc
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
