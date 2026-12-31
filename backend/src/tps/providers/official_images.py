"""The Docker official-images list (D-72, M51b): which tags of a Docker Hub official image
(`library/<name>`) are still built, from `docker-library/official-images` on GitHub.

An installed tag missing from it is no longer rebuilt (a note only, never a support date or
finding). A fixed patch tag such as `14.3-bullseye` drops off when 14.4 ships.
"""

from urllib.parse import quote

from tps.providers.base import Http, HttpStatusError, ProviderError
from tps.schemas.evidence import OfficialEntry

NAME = "Docker official images"
RAW = "https://raw.githubusercontent.com/docker-library/official-images/master/library"
SITE = "https://github.com/docker-library/official-images/blob/master/library"


def page_url(name: str) -> str:
    return f"{SITE}/{name}"


def entries(text: str) -> list[OfficialEntry]:
    """D-85: each entry (a blank-line separated block with `Tags:`) with its `Tags` and
    `SharedTags` together, and its `Architectures`, in order."""
    out: list[OfficialEntry] = []
    tags: list[str] = []
    arches: list[str] = []

    def close() -> None:
        if tags:
            out.append(OfficialEntry(tags=list(dict.fromkeys(tags)), architectures=list(arches)))
        tags.clear()
        arches.clear()

    for line in text.splitlines():
        if not line.strip():
            close()
            continue
        key, sep, value = line.partition(":")
        if not sep or line[:1].isspace():
            continue
        items = [t.strip() for t in value.split(",") if t.strip()]
        if key.strip() in ("Tags", "SharedTags"):
            tags.extend(items)
        elif key.strip() == "Architectures":
            arches.extend(items)
    close()
    return out


def parse(text: str) -> list[str]:
    """Every tag the file names on its `Tags:` and `SharedTags:` lines, in order."""
    return list(dict.fromkeys(t for e in entries(text) for t in e.tags))


async def read(http: Http, name: str) -> list[OfficialEntry] | None:
    """The entries still built for `library/<name>` (None: not an official image)."""
    try:
        text = await http.text(f"{RAW}/{quote(name)}")
    except HttpStatusError as exc:
        if exc.status_code == 404:
            return None
        raise ProviderError(f"{NAME} {name}: HTTP {exc.status_code}") from exc
    found = entries(text)
    if not found:
        raise ProviderError(f"{NAME} {name}: no Tags lines")
    return found


async def tags(http: Http, name: str) -> list[str] | None:
    """The tags still built for `library/<name>` (None: not an official image)."""
    found = await read(http, name)
    return None if found is None else list(dict.fromkeys(t for e in found for t in e.tags))
