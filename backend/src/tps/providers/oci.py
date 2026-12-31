"""Tags from any other public registry (D-72, M51b): the standard registry API that skopeo,
crane and regctl use (`/v2/<name>/tags/list`), called directly, so no CLI ships.

Anonymous only: a `401` with a `Bearer` challenge is answered with an anonymous token from
the challenge's realm; a registry that still refuses (or asks for Basic auth) needs a login,
and the image's tags are not checked. A tag list names no dates and no digests, so each
installed tag's digest comes from a manifest `HEAD` (not a pull). Registries backed by
Google's Artifact Registry (`registry.k8s.io`, `gcr.io`) also list each manifest's upload
time and digest, which are kept.

The list comes in name order or push order, depending on the registry, never newest first,
so every page is read up to `MAX_PAGES`; past that the tags are not checked rather than
reported as "no newer tag".
"""

import re
from collections.abc import Iterable
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any
from urllib.parse import quote, urlencode, urljoin

from tps.providers.base import Http, HttpStatusError, ProviderError
from tps.schemas.evidence import ImageTag

PAGE_SIZE = 1000
MAX_PAGES = 20
MANIFEST_TYPES = ", ".join(
    (
        "application/vnd.oci.image.index.v1+json",
        "application/vnd.docker.distribution.manifest.list.v2+json",
        "application/vnd.oci.image.manifest.v1+json",
        "application/vnd.docker.distribution.manifest.v2+json",
    )
)
_CHALLENGE = re.compile(r'(\w+)="([^"]*)"')
_NEXT = re.compile(r"<([^>]+)>\s*;\s*rel=\"?next\"?")
# Public pages for a repository's tags, where a registry has one.
_PAGES = {
    "public.ecr.aws": "https://gallery.ecr.aws/{path}",
    "mcr.microsoft.com": "https://mcr.microsoft.com/artifact/mar/{path}/tags",
    "registry.gitlab.com": "https://gitlab.com/{path}/container_registry",
}


class LoginRequired(ProviderError):
    """The registry wants credentials to list this repository (TPS uses none)."""


@dataclass
class Listing:
    """`truncated`: more tags remained after `MAX_PAGES` pages."""

    tags: list[ImageTag] = field(default_factory=list[ImageTag])
    truncated: bool = False


def page_url(host: str, path: str) -> str | None:
    template = _PAGES.get(host)
    return template.format(path=path) if template else None


def _base(host: str) -> str:
    return f"https://{host}"


async def _token(http: Http, challenge: str, host: str, path: str) -> str:
    """An anonymous pull token from a `Bearer realm=…,service=…,scope=…` challenge."""
    scheme, _, params = challenge.partition(" ")
    if scheme.lower() != "bearer":
        raise LoginRequired(f"{host} needs a login to list {path}'s tags")
    fields = dict(_CHALLENGE.findall(params))
    realm = fields.get("realm")
    if not realm:
        raise ProviderError(f"{host}: unreadable login challenge")
    query = {"scope": fields.get("scope") or f"repository:{path}:pull"}
    if fields.get("service"):
        query["service"] = fields["service"]
    try:
        data = await http.json(f"{realm}?{urlencode(query)}")
    except HttpStatusError as exc:
        if exc.status_code in (401, 403):
            raise LoginRequired(f"{host} needs a login to list {path}'s tags") from exc
        raise ProviderError(f"{host}: token request failed (HTTP {exc.status_code})") from exc
    token = data.get("token") or data.get("access_token") if isinstance(data, dict) else None
    if not isinstance(token, str) or not token:
        raise ProviderError(f"{host}: the token response named no token")
    return token


class _Session:
    """One repository's requests: the anonymous token, fetched once when challenged."""

    def __init__(
        self, http: Http, host: str, path: str, kept: str = "the last tags fetched are kept"
    ) -> None:
        self.http, self.host, self.path, self.kept = http, host, path, kept
        self.headers: dict[str, str] = {}

    def _error(self, exc: HttpStatusError) -> ProviderError:
        if exc.status_code == 429:
            return ProviderError(
                f"{self.host} {self.path}: rate limit reached (HTTP 429); {self.kept}."
            )
        if exc.status_code == 404:
            return ProviderError(f"{self.host} lists no repository {self.path}")
        if exc.status_code in (401, 403):
            return LoginRequired(f"{self.host} needs a login to list {self.path}'s tags")
        return ProviderError(f"{self.host} {self.path}: HTTP {exc.status_code}")

    async def request(self, method: str, url: str, accept: str | None = None) -> Any:
        extra = {"Accept": accept} if accept else {}
        call = self.http.head if method == "HEAD" else self.http.get
        try:
            return await call(url, {**self.headers, **extra})
        except HttpStatusError as exc:
            challenge = exc.headers.get("www-authenticate", "")
            if exc.status_code != 401 or "Authorization" in self.headers or not challenge:
                raise self._error(exc) from exc
        token = await _token(self.http, challenge, self.host, self.path)
        self.headers = {"Authorization": f"Bearer {token}"}
        try:
            return await call(url, {**self.headers, **extra})
        except HttpStatusError as exc:
            raise self._error(exc) from exc


def _manifest_dates(data: dict[str, Any]) -> dict[str, ImageTag]:
    """Artifact Registry's extension: `manifest` maps each digest to its tags and upload
    time (milliseconds)."""
    out: dict[str, ImageTag] = {}
    manifests = data.get("manifest")
    if not isinstance(manifests, dict):
        return out
    for digest, info in manifests.items():
        if not isinstance(info, dict) or not isinstance(digest, str):
            continue
        ms = info.get("timeUploadedMs")
        pushed = (
            datetime.fromtimestamp(int(ms) / 1000, UTC).date()
            if isinstance(ms, str) and ms.isdigit()
            else None
        )
        for name in info.get("tag") or ():
            if isinstance(name, str):
                out[name] = ImageTag(name=name, pushed_on=pushed, digest=digest)
    return out


async def tags(http: Http, host: str, path: str) -> Listing:
    """Every tag of `host/path`, up to `MAX_PAGES` pages of `PAGE_SIZE` (`Link` paging)."""
    s = _Session(http, host, path)
    url: str | None = f"{_base(host)}/v2/{quote(path)}/tags/list?n={PAGE_SIZE}"
    out = Listing()
    pages = 0
    while url is not None:
        if pages == MAX_PAGES:
            out.truncated = True
            break
        resp = await s.request("GET", url)
        pages += 1
        try:
            data = resp.json()
        except ValueError as exc:
            raise ProviderError(f"{host} {path}: response is not JSON") from exc
        names = data.get("tags") if isinstance(data, dict) else None
        if not isinstance(names, list):
            raise ProviderError(f"{host} {path}: unexpected response")
        known = _manifest_dates(data)
        out.tags.extend(known.get(n) or ImageTag(name=n) for n in names if isinstance(n, str) and n)
        link = _NEXT.search(resp.headers.get("link", ""))
        url = urljoin(f"{_base(host)}/", link[1]) if link else None
    return out


async def digest(http: Http, host: str, path: str, tag: str) -> str | None:
    """The digest `tag` points to now, from a manifest `HEAD` (None: gone, or not given)."""
    s = _Session(http, host, path)
    url = f"{_base(host)}/v2/{quote(path)}/manifests/{quote(tag)}"
    try:
        resp = await s.request("HEAD", url, MANIFEST_TYPES)
    except ProviderError as exc:
        if str(exc).startswith(f"{host} lists no repository"):
            return None  # the tag is gone (a manifest 404)
        raise
    value = resp.headers.get("docker-content-digest")
    return value if isinstance(value, str) and value else None


async def tagged(
    http: Http, host: str, path: str, installed: Iterable[str]
) -> tuple[Listing, dict[str, str | None]]:
    """The listing, and each installed tag's current digest (listed tags only: an unlisted
    one is gone)."""
    listing = await tags(http, host, path)
    by_name = {t.name: t for t in listing.tags}
    digests: dict[str, str | None] = {}
    for name in installed:
        t = by_name.get(name)
        if t is None:
            continue
        digests[name] = t.digest or await digest(http, host, path, name)
    return listing, digests


# --- D-84: an overwritten tag's config (its build steps), never its layers ---

PLATFORM = ("linux", "amd64")
IMAGE_TYPES = ", ".join(
    (
        "application/vnd.oci.image.manifest.v1+json",
        "application/vnd.docker.distribution.manifest.v2+json",
    )
)


@dataclass(frozen=True)
class Config:
    """One platform's config file: its build steps (`history[].created_by`), `Env` and
    `Labels` (D-85: an ubuntu base's version label)."""

    platform: str  # `linux/amd64`
    steps: list[str]
    env: list[str]
    labels: dict[str, str] = field(default_factory=dict[str, str])


def _json_of(resp: Any, what: str) -> dict[str, Any]:
    try:
        data = resp.json()
    except ValueError as exc:
        raise ProviderError(f"{what}: response is not JSON") from exc
    if not isinstance(data, dict):
        raise ProviderError(f"{what}: unexpected response")
    return data


async def config(http: Http, host: str, path: str, tag: str) -> Config | None:
    """The tag's manifest (an index picks `linux/amd64`, else the first platform), then
    that image's manifest and its config blob: three small requests, no layer is
    downloaded. None: the tag is gone."""
    s = _Session(http, host, path, kept="the last reading is kept")
    base = f"{_base(host)}/v2/{quote(path)}"
    what = f"{host} {path}:{tag}"
    try:
        top = _json_of(
            await s.request("GET", f"{base}/manifests/{quote(tag)}", MANIFEST_TYPES), what
        )
    except ProviderError as exc:
        if str(exc).startswith(f"{host} lists no repository"):
            return None
        raise
    platform = "/".join(PLATFORM)
    manifest = top
    if isinstance(top.get("manifests"), list):
        entries = [m for m in top["manifests"] if isinstance(m, dict)]

        def plat(m: dict[str, Any]) -> tuple[Any, Any]:
            p = m.get("platform")
            return (p.get("os"), p.get("architecture")) if isinstance(p, dict) else (None, None)

        pick = next((m for m in entries if plat(m) == PLATFORM), None) or next(
            (m for m in entries if plat(m)[0] not in (None, "unknown")), None
        )
        if pick is None or not isinstance(pick.get("digest"), str):
            raise ProviderError(f"{what}: the index names no image")
        platform = "/".join(str(x) for x in plat(pick))
        manifest = _json_of(
            await s.request("GET", f"{base}/manifests/{pick['digest']}", IMAGE_TYPES), what
        )
    cfg = manifest.get("config")
    digest = cfg.get("digest") if isinstance(cfg, dict) else None
    if not isinstance(digest, str):
        raise ProviderError(f"{what}: the manifest names no config")
    blob = _json_of(await s.request("GET", f"{base}/blobs/{digest}"), what)
    history = blob.get("history")
    steps = [
        h["created_by"]
        for h in (history if isinstance(history, list) else [])
        if isinstance(h, dict) and isinstance(h.get("created_by"), str)
    ]
    inner = blob.get("config")
    env = inner.get("Env") if isinstance(inner, dict) else None
    labels = inner.get("Labels") if isinstance(inner, dict) else None
    return Config(
        platform=platform,
        steps=steps,
        env=[e for e in (env if isinstance(env, list) else []) if isinstance(e, str)],
        labels={
            str(k): v
            for k, v in (labels.items() if isinstance(labels, dict) else ())
            if isinstance(v, str)
        },
    )
