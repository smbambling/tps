"""D-71: the base images a Dockerfile names, pure.

Reads the `FROM` lines, their stage names and the global `ARG` defaults those lines use;
nothing is built, pulled or run. `FROM scratch` and `FROM <earlier stage>` add no image. The
image at the root of the last stage is the final stage's; every other image is a build stage.
Each reference is matched to the catalog's container images and to the base images already in
the draft, then listed for the user to tick.
"""

import re
from collections.abc import Sequence
from dataclasses import dataclass, field

from tps.domain import image_names
from tps.schemas.common import BaseImageRole
from tps.schemas.images import (
    DockerfileKind,
    DockerfileRead,
    DockerfileReference,
    DockerfileState,
    DraftBaseImage,
)

MAX_CHARS = 256 * 1024

_DIRECTIVE = re.compile(r"^#\s*([A-Za-z]+)\s*=\s*(\S+)\s*$")
_HEREDOC = re.compile(r"<<(-?)([\"']?)([A-Za-z_][A-Za-z0-9_]*)\2")
_VAR = re.compile(
    r"\$(?:\{([A-Za-z_][A-Za-z0-9_]*)(?:(:?[-+])([^}]*))?\}|([A-Za-z_][A-Za-z0-9_]*))"
)
_ARG = re.compile(r"^([A-Za-z_][A-Za-z0-9_]*)(?:=(.*))?$")


@dataclass(frozen=True)
class CatalogImage:
    """A catalog container image product: its ID, name and full repository."""

    product_id: str
    display_name: str
    repository: str


@dataclass(frozen=True)
class _Line:
    number: int  # the first physical line of the instruction
    text: str


@dataclass
class _Stage:
    index: int
    line: int
    written: str
    name: str | None
    kind: DockerfileKind
    reference: str | None = None
    parent: int | None = None  # the earlier stage this one starts from
    note: str | None = None
    image: image_names.ImageName | None = None
    notes: list[str] = field(default_factory=list[str])


def _instructions(text: str) -> list[_Line]:
    """Logical instructions: parser directives honoured (escape), comments dropped, line
    continuations joined, heredoc bodies skipped (their text is not an instruction)."""
    lines = text.replace("\r\n", "\n").replace("\r", "\n").split("\n")
    escape = "\\"
    start = 0
    for i, raw in enumerate(lines):
        m = _DIRECTIVE.match(raw.strip())
        if not m:
            break
        if m.group(1).lower() == "escape" and m.group(2) in {"\\", "`"}:
            escape = m.group(2)
        start = i + 1
    out: list[_Line] = []
    buf: list[str] = []
    first = 0
    i = start
    while i < len(lines):
        raw = lines[i]
        stripped = raw.strip()
        i += 1
        if stripped.startswith("#") or (buf and not stripped):
            continue
        if not buf:
            if not stripped:
                continue
            first = i
        if stripped.endswith(escape):
            buf.append(stripped[: -len(escape)])
            continue
        buf.append(stripped)
        joined = " ".join(b.strip() for b in buf if b.strip())
        buf = []
        out.append(_Line(first, joined))
        for h in _HEREDOC.finditer(joined):
            end = h.group(3)
            while i < len(lines):
                body = lines[i]
                i += 1
                if (body.strip() if h.group(1) else body.rstrip()) == end:
                    break
    if buf:
        out.append(_Line(first, " ".join(b.strip() for b in buf if b.strip())))
    return out


def _words(text: str) -> list[str]:
    """Split on whitespace; quotes group and are removed."""
    words: list[str] = []
    cur: list[str] = []
    quote: str | None = None
    has = False
    for ch in text:
        if quote:
            if ch == quote:
                quote = None
            else:
                cur.append(ch)
        elif ch in "\"'":
            quote = ch
            has = True
        elif ch.isspace():
            if cur or has:
                words.append("".join(cur))
            cur, has = [], False
        else:
            cur.append(ch)
    if cur or has:
        words.append("".join(cur))
    return words


def _expand(text: str, args: dict[str, str | None]) -> tuple[str, list[str]]:
    """`$NAME`, `${NAME}`, `${NAME:-word}`, `${NAME-word}`, `${NAME:+word}`, `${NAME+word}`
    from the global ARGs. Returns the text and the names left without a value."""
    missing: list[str] = []

    def sub(m: re.Match[str]) -> str:
        name = m.group(1) or m.group(4)
        op, word = m.group(2), m.group(3) or ""
        declared = name in args
        value = args.get(name)
        if op in {":-", "-"}:
            if value or (op == "-" and declared and value is not None):
                return value or ""
            return word
        if op in {":+", "+"}:
            return word if (value if op == ":+" else declared) else ""
        if value is None:
            missing.append(name)
            return ""
        return value

    return _VAR.sub(sub, text), missing


def _stages(text: str) -> tuple[list[_Stage], list[str]]:
    args: dict[str, str | None] = {}
    stages: list[_Stage] = []
    notes: list[str] = []
    names: dict[str, int] = {}
    for line in _instructions(text):
        word, _, rest = line.text.partition(" ")
        op = word.upper()
        if op == "ARG" and not stages:
            for item in _words(rest):
                m = _ARG.match(item)
                if m:
                    args[m.group(1)] = m.group(2)
            continue
        if op != "FROM":
            continue
        index = len(stages)
        # Flags such as --platform=$BUILDPLATFORM name no image; their ARGs don't matter.
        unflagged = " ".join(w for w in rest.split() if not w.startswith("--"))
        expanded, missing = _expand(unflagged, args)
        parts = _words(expanded)
        name: str | None = None
        if len(parts) >= 3 and parts[-2].lower() == "as":
            name = parts[-1].lower()
            parts = parts[:-2]
        stage = _Stage(index, line.number, line.text, name, "unresolved")
        if missing:
            listed = ", ".join(sorted(set(missing)))
            stage.note = (
                f"ARG {listed} has no default before the first FROM, so the image can't be "
                "read. Give it a default or add this base image by hand."
            )
        elif len(parts) != 1:
            stage.note = "This FROM line names no single image."
        else:
            ref = parts[0]
            stage.reference = ref
            if ref.lower() == "scratch":
                stage.kind = "scratch"
                stage.note = "FROM scratch starts from an empty image: no base image."
            elif ref.lower() in names:
                stage.kind = "stage"
                stage.parent = names[ref.lower()]
                stage.note = f"Starts from the stage {ref.lower()}, not an image."
            else:
                try:
                    stage.image = image_names.parse(ref)
                    stage.kind = "image"
                except image_names.InvalidImageName as exc:
                    stage.note = str(exc)
        if name is not None:
            if name in names:
                notes.append(f"Line {line.number}: the stage name {name} is used twice.")
            names[name] = index
        stages.append(stage)
    return stages, notes


def _final_root(stages: Sequence[_Stage]) -> _Stage | None:
    """The stage whose image the last stage is built on (following FROM <stage>)."""
    if not stages:
        return None
    cur = stages[-1]
    seen: set[int] = set()
    while cur.kind == "stage" and cur.parent is not None and cur.index not in seen:
        seen.add(cur.index)
        cur = stages[cur.parent]
    return cur


def _match(
    name: image_names.ImageName, catalog: Sequence[CatalogImage]
) -> tuple[CatalogImage | None, str | None, str | None]:
    """The catalog image and the registry mirror the reference goes through (None: the
    repository's own), or a note when several images share its name."""
    for c in catalog:
        if c.repository == name.repository:
            return c, None, None
    head, _, last = name.repository.rpartition("/")
    same = [c for c in catalog if c.repository.rsplit("/", 1)[-1] == last]
    hub = [c for c in same if c.repository.startswith(f"{image_names.DOCKER_HUB}/library/")]
    pick = hub if len(hub) == 1 else same
    if len(pick) == 1:
        return pick[0], head, None
    if len(pick) > 1:
        listed = ", ".join(sorted(c.repository for c in pick))
        return None, None, f"Several catalog images are named {last} ({listed}); add it by hand."
    return None, None, None


def _pull_name(repository: str) -> str:
    """`docker.io/library/python` → `python`; other repositories as they are."""
    prefix = f"{image_names.DOCKER_HUB}/library/"
    if repository.startswith(prefix):
        return repository[len(prefix) :]
    if repository.startswith(f"{image_names.DOCKER_HUB}/"):
        return repository[len(image_names.DOCKER_HUB) + 1 :]
    return repository


def read(
    text: str, catalog: Sequence[CatalogImage], draft: Sequence[DraftBaseImage] = ()
) -> DockerfileRead:
    """Every FROM line as a reference to tick: its image, stage and suggested role, matched
    to the catalog and to the draft's base images (by stage name, else by image and role)."""
    if len(text) > MAX_CHARS:
        return DockerfileRead(
            references=[],
            notes=[f"The Dockerfile is over {MAX_CHARS // 1024} KB; TPS reads up to that size."],
        )
    stages, notes = _stages(text)
    if not stages:
        return DockerfileRead(references=[], notes=["No FROM line found."])
    root = _final_root(stages)
    if root is not None and root.kind == "scratch":
        notes.append(
            "The final stage starts FROM scratch, so no base image ships in it. Each image "
            "platform needs one final stage: mark the stage whose output ships as Final."
        )
    elif root is not None and root.kind == "unresolved":
        notes.append("The final stage's image can't be read, so no reference is marked Final.")
    unused = list(draft)
    refs: list[DockerfileReference] = []
    for s in stages:
        role: BaseImageRole | None = None
        product: CatalogImage | None = None
        registry: str | None = None
        state: DockerfileState = "no_image"
        existing: DraftBaseImage | None = None
        note = s.note
        tag = digest = repository = pull = None
        if s.kind == "image" and s.image is not None:
            img = s.image
            repository = img.repository
            pull = _pull_name(img.repository)
            digest = img.digest
            tag = img.tag
            if tag is None and digest is None:
                tag = "latest"
                note = "No tag, so Docker uses latest. Pin a tag, such as one with the distro."
            role = BaseImageRole.FINAL if s is root else BaseImageRole.BUILD
            product, registry, ambiguous = _match(img, catalog)
            if product is None:
                state = "not_in_catalog"
                note = ambiguous or note
            else:
                existing = _existing(unused, s.name, product.product_id, role)
                if existing is not None:
                    unused.remove(existing)
                    same = (
                        existing.product_id == product.product_id
                        and (existing.tag or "") == (tag or "")
                        and existing.role == role
                    )
                    state = "inside" if same else "differs"
                else:
                    state = "new"
        refs.append(
            DockerfileReference(
                line=s.line,
                written=s.written,
                stage_index=s.index,
                stage_name=s.name,
                kind=s.kind,
                reference=s.reference,
                repository=repository,
                pull_name=pull,
                tag=tag,
                digest=digest,
                registry=registry,
                role=role,
                product_id=product.product_id if product else None,
                product_name=product.display_name if product else None,
                state=state,
                existing_installation_id=existing.installation_id if existing else None,
                existing_tag=existing.tag if existing else None,
                note=note,
            )
        )
    return DockerfileRead(references=refs, notes=notes)


def _existing(
    draft: Sequence[DraftBaseImage], stage: str | None, product_id: str, role: BaseImageRole
) -> DraftBaseImage | None:
    """A draft base image this reference stands for: the same stage name, else the same
    image in the same role with no stage name."""
    if stage:
        for d in draft:
            if (d.stage_name or "").lower() == stage:
                return d
    for d in draft:
        if d.product_id == product_id and d.role == role and not d.stage_name:
            return d
    return None
