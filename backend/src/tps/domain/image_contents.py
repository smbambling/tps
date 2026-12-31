"""D-70: what a known base image's tag says is inside it, pure.

`postgres:15.20-trixie` is PostgreSQL 15.20 on Debian 13; `python:3.12.16-slim-bookworm` is
Python 3.12.16 on Debian 12; `golang:1.23-alpine3.20` is Go 1.23 on Alpine 3.20. Only Docker
Hub's official images listed in `KNOWN` are read; any other repository proposes nothing.
Each proposal is a suggestion the user ticks in the editor; TPS never pulls an image.
"""

import re
from collections.abc import Iterable, Sequence
from dataclasses import dataclass

from tps.domain import image_names
from tps.schemas.evidence import ImageDistro, OfficialEntry
from tps.schemas.images import (
    ContentInside,
    ContentProposal,
    ImageContentsProposal,
    ProposalState,
)


@dataclass(frozen=True)
class Product:
    """What a proposal needs to know of a catalog software product."""

    name: str
    slugs: tuple[str, ...]  # endoflife.date products (aliases included)
    distro: bool = False


PYTHON = Product("Python", ("python",))
POSTGRESQL = Product("PostgreSQL", ("postgresql",))
GO = Product("Go", ("go",))
NODE = Product("Node.js", ("nodejs", "node"))
NGINX = Product("nginx", ("nginx",))
DEBIAN = Product("Debian", ("debian",), distro=True)
UBUNTU = Product("Ubuntu", ("ubuntu",), distro=True)
ALPINE = Product("Alpine Linux", ("alpine-linux", "alpine"), distro=True)

# Docker Hub official image (docker.io/library/<name>) -> the product its version names.
KNOWN: dict[str, Product] = {
    "python": PYTHON,
    "postgres": POSTGRESQL,
    "golang": GO,
    "node": NODE,
    "nginx": NGINX,
    "debian": DEBIAN,
    "ubuntu": UBUNTU,
    "alpine": ALPINE,
}
DEBIAN_CODENAMES = {
    "buster": "10",
    "bullseye": "11",
    "bookworm": "12",
    "trixie": "13",
    "forky": "14",
}
UBUNTU_CODENAMES = {
    "focal": "20.04",
    "jammy": "22.04",
    "noble": "24.04",
    "oracular": "24.10",
    "plucky": "25.04",
    "questing": "25.10",
}
_VERSION = re.compile(r"^v?(\d+(?:\.\d+){0,3}(?:(?:a|b|rc)\d+)?)$")
_ALPINE = re.compile(r"^alpine(\d+\.\d+(?:\.\d+)?)$")


@dataclass(frozen=True)
class CatalogProduct:
    product_id: str
    display_name: str
    sources: tuple[str, ...]  # lifecycle and release source references
    operating_system: bool = False


@dataclass(frozen=True)
class Read:
    """One thing a tag says is inside: product, version and why."""

    product: Product
    version: str
    reason: str


def known_name(repository: str | None) -> str | None:
    """`docker.io/library/postgres` (or a mirror's `…/library/postgres`) → `postgres`."""
    if not repository:
        return None
    try:
        repo = image_names.parse(repository).repository
    except image_names.InvalidImageName:
        return None
    parts = repo.split("/")
    if len(parts) >= 3 and parts[-2] == "library" and parts[-1] in KNOWN:
        return parts[-1]
    return None


def read_tag(name: str, tag: str) -> tuple[list[Read], list[str]]:
    """What the tag of a known image says is inside it, and notes on what it leaves out."""
    product = KNOWN[name]
    tokens = [t for t in tag.strip().lower().split("-") if t]
    reads: list[Read] = []
    notes: list[str] = []
    distro: Read | None = None
    for token in tokens:
        if token in DEBIAN_CODENAMES:
            distro = Read(
                DEBIAN, DEBIAN_CODENAMES[token], f"{token} is Debian {DEBIAN_CODENAMES[token]}"
            )
        elif token in UBUNTU_CODENAMES:
            v = UBUNTU_CODENAMES[token]
            distro = Read(UBUNTU, v, f"{token} is Ubuntu {v}")
        elif m := _ALPINE.match(token):
            distro = Read(ALPINE, m.group(1), f"{token} is Alpine Linux {m.group(1)}")
        if distro is not None:
            break
    first = _VERSION.match(tokens[0]) if tokens else None
    if product.distro:
        if first and not (name == "alpine" and distro):
            reads.append(Read(product, first.group(1), f"{first.group(1)} in the tag"))
        elif distro is not None and distro.product == product:
            reads.append(distro)
        else:
            notes.append(f"The tag names no {product.name} release, such as {_example(name)}.")
        return reads, notes
    if first:
        reads.append(Read(product, first.group(1), f"{first.group(1)} in the tag"))
    else:
        notes.append(f"The tag names no {product.name} version, such as {_example(name)}.")
    # No distro release in the tag (-slim, a bare -alpine): the editor's pin hint already
    # says so whenever no content is marked as the distro, so no note repeats it here.
    if distro is not None:
        reads.append(distro)
    return reads, notes


def _example(name: str) -> str:
    return {
        "python": "3.12.16",
        "postgres": "16.4",
        "golang": "1.23.4",
        "node": "22.11",
        "nginx": "1.27.3",
        "debian": "bookworm or 12",
        "ubuntu": "noble or 24.04",
        "alpine": "3.20",
    }[name]


def match(product: Product, catalog: Iterable[CatalogProduct]) -> CatalogProduct | None:
    """The catalog's software product for a proposal: by its endoflife.date source, then by
    name; an operating system first for a distro, then the lowest product ID."""
    refs = {f"endoflife:{s}" for s in product.slugs}
    names = {product.name.casefold(), *product.slugs}
    found = [c for c in catalog if refs & set(c.sources)] or [
        c for c in catalog if c.display_name.casefold() in names
    ]
    found.sort(key=lambda c: (product.distro and not c.operating_system, c.product_id))
    return found[0] if found else None


def _covers(existing: str | None, version: str) -> bool:
    """A recorded 3.12.16 already says what a tag's 3.12 says."""
    return existing is not None and (existing == version or existing.startswith(version + "."))


def propose(
    repository: str | None,
    tag: str,
    catalog: Sequence[CatalogProduct],
    inside: Sequence[ContentInside] = (),
) -> ImageContentsProposal:
    """The contents a known image's tag suggests, each matched to the catalog and to what
    is already recorded inside the image. Unknown repositories propose nothing."""
    name = known_name(repository)
    text = tag.strip()
    if text and image_names.looks_like_name(text):
        try:
            text = image_names.split_tag(text, repository).tag or ""
        except image_names.InvalidImageName:
            text = ""
    if name is None or not text:
        return ImageContentsProposal(repository=repository, tag=text, known=name is not None)
    reads, notes = read_tag(name, text)
    proposals: list[ContentProposal] = []
    for r in reads:
        found = match(r.product, catalog)
        existing = [c for c in inside if found and c.product_id == found.product_id]
        same = next((c for c in existing if _covers(c.recorded_version, r.version)), None)
        held = same or (existing[0] if existing else None)
        if found is None:
            state: ProposalState = "not_in_catalog"
        elif same is not None:
            state = "inside"
        elif held is not None:
            state = "differs"
        else:
            state = "new"
        proposals.append(
            ContentProposal(
                name=r.product.name,
                version=r.version,
                distro=r.product.distro,
                reason=r.reason,
                product_id=found.product_id if found else None,
                product_name=found.display_name if found else None,
                state=state,
                existing_installation_id=held.installation_id if held else None,
                existing_version=held.recorded_version if held else None,
                lifecycle_source=f"endoflife:{r.product.slugs[0]}",
            )
        )
    return ImageContentsProposal(
        repository=repository, tag=text, known=True, proposals=proposals, notes=notes
    )


# --- D-85: a build's distro from Docker's official-images list ---

DISTROS: dict[str, Product] = {p.slugs[0]: p for p in (DEBIAN, UBUNTU, ALPINE)}


def distro_release(token: str) -> tuple[Product, str] | None:
    """A tag token that names a distro release: a Debian or Ubuntu codename (`trixie` →
    Debian 13) or `alpine3.25` (Alpine Linux 3.25). A bare `alpine` names no release."""
    t = token.strip().lower()
    if t in DEBIAN_CODENAMES:
        return DEBIAN, DEBIAN_CODENAMES[t]
    if t in UBUNTU_CODENAMES:
        return UBUNTU, UBUNTU_CODENAMES[t]
    if m := _ALPINE.match(t):
        return ALPINE, ".".join(m.group(1).split(".")[:2])
    return None


def _windows(entry: OfficialEntry) -> bool:
    return bool(entry.architectures) and all(
        a.strip().lower().startswith("windows-") for a in entry.architectures
    )


def distro_from_official(tag: str, entries: Sequence[OfficialEntry] | None) -> ImageDistro | None:
    """The Linux entry whose tags hold the build's tag, then the first of its tags that
    names a distro release (`3.12-slim` → `3.12-slim-trixie` → Debian 13). Windows entries
    sharing the tag (`latest`) are skipped. None: the list no longer names the tag (a fixed
    patch tag dropped when the next patch shipped), so the build steps are read."""
    text = tag.strip()
    if not text or not entries:
        return None
    entry = next((e for e in entries if text in e.tags and not _windows(e)), None)
    if entry is None:
        return None
    for full in entry.tags:
        for token in full.split("-"):
            found = distro_release(token)
            if found is not None:
                product, version = found
                return ImageDistro(
                    name=product.name,
                    version=version,
                    slug=product.slugs[0],
                    source="official_images",
                    detail=full,
                )
    return None
