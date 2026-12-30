"""Container image names as people type them (D-65 note, 2026-12-29), pure.

A catalog image product stores its repository in full, `docker.io/library/postgres`, the
form registries and Kubernetes use. People rarely type that: they paste what they pull
(`postgres:16.4-bookworm`, `bitnami/postgresql`, `quay.io/prometheus/node-exporter:v1.8.2`)
or an image page (Docker Hub `https://hub.docker.com/_/postgres`, Quay, GitHub packages).
`parse` reads any of these
and returns the full repository, plus any tag or digest found, which belong on each
platform or software set rather than on the catalog product.
"""

import re
from dataclasses import dataclass
from urllib.parse import unquote, urlsplit

DOCKER_HUB = "docker.io"
_HUB_ALIASES = frozenset(
    {"docker.io", "index.docker.io", "registry-1.docker.io", "registry.hub.docker.com"}
)
# Registry hosts a pasted https:// link may name directly; the path is the image name.
_REGISTRY_HOSTS = _HUB_ALIASES | frozenset(
    {
        "ghcr.io",
        "quay.io",
        "gcr.io",
        "registry.k8s.io",
        "public.ecr.aws",
        "mcr.microsoft.com",
        "registry.access.redhat.com",
        "registry.redhat.io",
        "registry.gitlab.com",
    }
)
_COMPONENT = re.compile(r"^[a-z0-9]+(?:(?:[._]|__|-+)[a-z0-9]+)*$")
_TAG = re.compile(r"^[A-Za-z0-9_][A-Za-z0-9_.-]{0,127}$")
_DIGEST = re.compile(r"^[a-z0-9]+(?:[+._-][a-z0-9]+)*:[A-Fa-f0-9]{32,}$")


class InvalidImageName(ValueError):
    pass


@dataclass(frozen=True)
class ImageName:
    repository: str  # `docker.io/library/postgres`
    tag: str | None = None
    digest: str | None = None


_PULL_HINT = "Enter the name you would docker pull, such as ghcr.io/owner/app or postgres."


def _from_url(text: str) -> str:
    """A registry's image page as a pull reference (Docker Hub, Quay, GitHub packages).
    A URL on a registry host itself (`https://ghcr.io/owner/app`) drops its scheme; a link
    to any other web page is refused, since its path is not an image name."""
    url = urlsplit(text)
    host = (url.hostname or "").lower()
    parts = [unquote(p) for p in url.path.split("/") if p]
    if host in {"hub.docker.com", "www.docker.com"}:
        if len(parts) >= 2 and parts[0] == "_":
            return f"{DOCKER_HUB}/library/{parts[1]}"
        if len(parts) >= 3 and parts[0] == "r":
            return f"{DOCKER_HUB}/{parts[1]}/{parts[2]}"
        if len(parts) >= 3 and parts[0] == "layers":
            tag = f":{parts[3]}" if len(parts) >= 4 else ""
            return f"{DOCKER_HUB}/{parts[1]}/{parts[2]}{tag}"
        raise InvalidImageName(
            "That Docker Hub link is not an image page, such as hub.docker.com/_/postgres."
        )
    if host == "quay.io" and parts[:1] == ["repository"]:
        if len(parts) >= 3:
            return f"quay.io/{parts[1]}/{parts[2]}"
        raise InvalidImageName("That Quay link is not an image page. " + _PULL_HINT)
    if host in {"github.com", "www.github.com"}:
        # github.com/OWNER/REPO/pkgs/container/NAME and
        # github.com/(users|orgs)/OWNER/packages/container/package/NAME → ghcr.io/OWNER/NAME
        if len(parts) >= 5 and parts[2:4] == ["pkgs", "container"]:
            return f"ghcr.io/{parts[0]}/{parts[4]}"
        if (
            len(parts) >= 6
            and parts[0] in {"users", "orgs"}
            and parts[2:5]
            == [
                "packages",
                "container",
                "package",
            ]
        ):
            return f"ghcr.io/{parts[1]}/{parts[5]}"
        raise InvalidImageName(
            "That GitHub link is not a container package page, such as "
            "github.com/OWNER/REPO/pkgs/container/NAME. " + _PULL_HINT
        )
    if host in _REGISTRY_HOSTS:
        return "/".join([url.netloc, *parts])
    raise InvalidImageName(
        f"{host or text} is a web page, not an image registry TPS can read. " + _PULL_HINT
    )


def parse(text: str) -> ImageName:
    """`postgres:16.4-bookworm` → docker.io/library/postgres, tag 16.4-bookworm."""
    ref = text.strip()
    if ref.lower().startswith("docker pull "):
        ref = ref[len("docker pull ") :].strip()
    if not ref:
        raise InvalidImageName("Enter the image name, such as postgres or postgres:16.4-bookworm.")
    if re.match(r"^https?://", ref, re.IGNORECASE):
        ref = _from_url(ref)
    # `nginx: 1.30.9` as typed: spaces around the tag or digest separator mean nothing.
    ref = re.sub(r"\s*([:@])\s*", r"\1", ref)
    digest = None
    if "@" in ref:
        ref, digest = ref.split("@", 1)
        if not _DIGEST.match(digest):
            raise InvalidImageName(f"{digest} is not an image digest, such as sha256:….")
    tag = None
    head, _, last = ref.rpartition("/")
    if ":" in last:
        last, tag = last.split(":", 1)
        if not _TAG.match(tag):
            raise InvalidImageName(f"{tag} is not an image tag.")
    parts = [p for p in [*head.split("/"), last] if p]
    if not parts:
        raise InvalidImageName("Enter the image name, such as postgres or postgres:16.4-bookworm.")
    first = parts[0]
    if len(parts) > 1 and ("." in first or ":" in first or first == "localhost"):
        host = first.lower()
        path = parts[1:]
    else:
        host = DOCKER_HUB
        path = parts
    if host in _HUB_ALIASES:
        host = DOCKER_HUB
        if len(path) == 1:
            path = ["library", *path]
    path = [p.lower() for p in path]
    bad = [p for p in path if not _COMPONENT.match(p)]
    if bad:
        raise InvalidImageName(
            f"{text.strip()} is not an image name, such as postgres:16.4-bookworm."
        )
    return ImageName("/".join([host, *path]), tag, digest)


def looks_like_name(tag: str) -> bool:
    """A tag never holds `:`, `/` or `@`; one that does was typed as a whole image name."""
    return any(c in tag for c in ":/@")


def split_tag(typed: str, chosen_repository: str | None) -> ImageName:
    """D-65 note: a base image row's Tag field filled with the whole name
    (`postgres:15.20-trixie`) gives back that name's tag and digest. The name must be the
    chosen image (same repository, or the same image name through a registry mirror)."""
    name = parse(typed)
    if name.tag is None:
        raise InvalidImageName(
            f"The tag field holds {typed.strip()}, an image name with no tag. Enter only the "
            "tag, such as 16.4-bookworm."
        )
    if chosen_repository:
        chosen = parse(chosen_repository).repository
        if name.repository != chosen and _last(name.repository) != _last(chosen):
            raise InvalidImageName(
                f"The tag field holds {typed.strip()}, which is {name.repository}, not the "
                f"image chosen ({chosen}). Pick that image or enter only the tag."
            )
    return name


def _last(repository: str) -> str:
    return repository.rsplit("/", 1)[-1]


def last_part(repository: str) -> str:
    """`docker.io/library/python` → `python`: the short name a build is shown with (D-73)."""
    return _last(repository.strip().strip("/"))
