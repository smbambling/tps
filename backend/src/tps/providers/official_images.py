"""The Docker official-images list (D-72, M51b): which tags of a Docker Hub official image
(`library/<name>`) are still built, from `docker-library/official-images` on GitHub.

An installed tag missing from it is no longer rebuilt (a note only, never a support date or
finding). A fixed patch tag such as `14.3-bullseye` drops off when 14.4 ships.
"""

from urllib.parse import quote

from tps.providers.base import Http, HttpStatusError, ProviderError

NAME = "Docker official images"
RAW = "https://raw.githubusercontent.com/docker-library/official-images/master/library"
SITE = "https://github.com/docker-library/official-images/blob/master/library"


def page_url(name: str) -> str:
    return f"{SITE}/{name}"


def parse(text: str) -> list[str]:
    """Every tag the file names on its `Tags:` and `SharedTags:` lines, in order."""
    out: list[str] = []
    for line in text.splitlines():
        key, sep, value = line.partition(":")
        if sep and key.strip() in ("Tags", "SharedTags"):
            out.extend(t.strip() for t in value.split(",") if t.strip())
    return list(dict.fromkeys(out))


async def tags(http: Http, name: str) -> list[str] | None:
    """The tags still built for `library/<name>` (None: not an official image)."""
    try:
        text = await http.text(f"{RAW}/{quote(name)}")
    except HttpStatusError as exc:
        if exc.status_code == 404:
            return None
        raise ProviderError(f"{NAME} {name}: HTTP {exc.status_code}") from exc
    found = parse(text)
    if not found:
        raise ProviderError(f"{NAME} {name}: no Tags lines")
    return found
