"""Read a Helm chart archive, imported values, and imported manifests (SPEC §3).

Everything is parsed in memory: nothing is extracted to disk, templates and hooks
are never rendered or run, and no cluster is contacted. Uploaded documents are
parsed and discarded by the caller.
"""

import copy
import io
import posixpath
import tarfile
from collections.abc import Iterator, Mapping
from typing import Any

import yaml

from tps.schemas.common import VersionProvenance
from tps.schemas.helm import ChartImage, DiscoveredChart

MAX_MEMBERS = 5_000
MAX_FILE_BYTES = 5 * 1024 * 1024
MAX_TOTAL_BYTES = 64 * 1024 * 1024
MAX_DEPTH = 5

Files = dict[str, bytes]


class ChartReadError(ValueError):
    """The archive or an imported document could not be read."""


# --- YAML documents ---


def load_values(text: str) -> dict[str, Any]:
    try:
        doc = yaml.safe_load(text)
    except yaml.YAMLError as exc:
        raise ChartReadError(
            f"The values file is not valid YAML ({exc.__class__.__name__})."
        ) from exc
    if doc is None:
        return {}
    if not isinstance(doc, dict):
        raise ChartReadError("The values file must be a YAML mapping.")
    return doc


def deep_merge(base: Mapping[str, Any], override: Mapping[str, Any]) -> dict[str, Any]:
    """Helm-style: maps merge recursively; any other value replaces; null deletes a key."""
    out = copy.deepcopy(dict(base))
    for k, v in override.items():
        if v is None:
            out.pop(k, None)
        elif isinstance(v, Mapping) and isinstance(out.get(k), Mapping):
            out[k] = deep_merge(out[k], v)
        else:
            out[k] = copy.deepcopy(v)
    return out


def _scalar(v: Any) -> str | None:
    if v is None or isinstance(v, bool | dict | list):
        return None
    s = str(v).strip()
    return s or None


def split_image(ref: str) -> tuple[str, str | None, str | None]:
    """`registry:5000/org/app:1.2@sha256:…` → (repository, tag, digest)."""
    ref = ref.strip()
    digest = None
    if "@" in ref:
        ref, digest = ref.split("@", 1)
    repo, tag = ref, None
    slash = ref.rfind("/")
    colon = ref.rfind(":")
    if colon > slash:
        repo, tag = ref[:colon], ref[colon + 1 :] or None
    return repo, tag, digest


def values_images(values: Mapping[str, Any], provenance: VersionProvenance) -> list[ChartImage]:
    """Images in a values tree: maps with `repository` (+ `tag`, `registry`, `digest`),
    or `image: "repo:tag"` strings."""
    out: list[ChartImage] = []

    def walk(node: Any, path: str) -> None:
        if isinstance(node, Mapping):
            repo = _scalar(node.get("repository"))
            if repo is not None and isinstance(node.get("repository"), str):
                registry = _scalar(node.get("registry"))
                full = f"{registry}/{repo}" if registry else repo
                r, inline_tag, inline_digest = split_image(full)
                out.append(
                    ChartImage(
                        path=path or "(root)",
                        repository=r,
                        tag=_scalar(node.get("tag")) or inline_tag,
                        digest=_scalar(node.get("digest")) or inline_digest,
                        provenance=provenance,
                    )
                )
                return
            for k, v in node.items():
                key = str(k)
                sub = f"{path}.{key}" if path else key
                if key == "image" and isinstance(v, str) and v.strip():
                    r, tag, digest = split_image(v)
                    out.append(
                        ChartImage(
                            path=sub, repository=r, tag=tag, digest=digest, provenance=provenance
                        )
                    )
                else:
                    walk(v, sub)
        elif isinstance(node, list):
            for i, v in enumerate(node):
                walk(v, f"{path}[{i}]")

    walk(values, "")
    return out


def _pod_specs(doc: Mapping[str, Any]) -> Iterator[Mapping[str, Any]]:
    kind = doc.get("kind")
    spec = doc.get("spec")
    if not isinstance(spec, Mapping):
        return
    if kind == "Pod":
        yield spec
    elif kind == "CronJob":
        job = spec.get("jobTemplate", {})
        tmpl = job.get("spec", {}).get("template", {}) if isinstance(job, Mapping) else {}
        if isinstance(tmpl, Mapping) and isinstance(tmpl.get("spec"), Mapping):
            yield tmpl["spec"]
    else:
        tmpl = spec.get("template")
        if isinstance(tmpl, Mapping) and isinstance(tmpl.get("spec"), Mapping):
            yield tmpl["spec"]


def manifest_images(text: str) -> list[ChartImage]:
    """Container images of the workloads in a rendered manifest (multi-document YAML)."""
    try:
        docs = list(yaml.safe_load_all(text))
    except yaml.YAMLError as exc:
        raise ChartReadError(f"The manifest is not valid YAML ({exc.__class__.__name__}).") from exc
    flat: list[Mapping[str, Any]] = []
    for d in docs:
        if isinstance(d, Mapping):
            if d.get("kind") == "List" and isinstance(d.get("items"), list):
                flat.extend(i for i in d["items"] if isinstance(i, Mapping))
            else:
                flat.append(d)
    out: list[ChartImage] = []
    for d in flat:
        meta = d.get("metadata")
        name = meta.get("name") if isinstance(meta, Mapping) else None
        for spec in _pod_specs(d):
            for field in ("initContainers", "containers"):
                for c in spec.get(field) or []:
                    if not isinstance(c, Mapping) or not isinstance(c.get("image"), str):
                        continue
                    repo, tag, digest = split_image(c["image"])
                    out.append(
                        ChartImage(
                            path=f"{d.get('kind')}/{name or '?'}/{c.get('name') or '?'}",
                            repository=repo,
                            tag=tag,
                            digest=digest,
                            provenance=VersionProvenance.HELM_MANIFEST,
                        )
                    )
    return out


# --- Archive ---


def _read_tar(data: bytes) -> Files:
    """Regular files of a .tgz, in memory, with size and count limits."""
    try:
        tar = tarfile.open(fileobj=io.BytesIO(data), mode="r:*")
    except (tarfile.TarError, OSError, EOFError) as exc:
        raise ChartReadError("The chart archive is not a readable .tgz file.") from exc
    files: Files = {}
    total = 0
    with tar:
        for n, member in enumerate(tar):
            if n >= MAX_MEMBERS:
                raise ChartReadError("The chart archive has too many files.")
            if not member.isfile():
                continue  # directories, links and devices are ignored
            if member.size > MAX_FILE_BYTES:
                continue
            total += member.size
            if total > MAX_TOTAL_BYTES:
                raise ChartReadError("The chart archive is too large.")
            name = posixpath.normpath(member.name.lstrip("/"))
            if name.startswith(".."):
                continue
            f = tar.extractfile(member)
            if f is not None:
                files[name] = f.read()
    return files


def _yaml_file(files: Files, path: str) -> Any:
    raw = files.get(path)
    if raw is None:
        return None
    try:
        return yaml.safe_load(raw.decode("utf-8", errors="replace"))
    except yaml.YAMLError as exc:
        raise ChartReadError(f"{path} is not valid YAML.") from exc


def _root_dir(files: Files) -> str:
    roots = sorted({p.split("/", 1)[0] for p in files if p.endswith("/Chart.yaml")})
    for r in roots:
        if f"{r}/Chart.yaml" in files:
            return r
    if "Chart.yaml" in files:
        return ""
    raise ChartReadError("No Chart.yaml in the chart archive.")


def _join(*parts: str) -> str:
    return "/".join(p for p in parts if p)


def _lookup(values: Mapping[str, Any], dotted: str) -> Any:
    node: Any = values
    for part in dotted.split("."):
        if not isinstance(node, Mapping) or part not in node:
            return None
        node = node[part]
    return node


def _enabled(condition: str | None, parent_values: Mapping[str, Any]) -> bool:
    """Helm: the first condition path that resolves to a boolean decides; else enabled."""
    if not condition:
        return True
    for path in condition.split(","):
        value = _lookup(parent_values, path.strip())
        if isinstance(value, bool):
            return value
    return True


def _chart(
    files: Files,
    base: str,
    *,
    path: str,
    parent_values: Mapping[str, Any] | None,
    override: Mapping[str, Any] | None,
    depth: int,
) -> tuple[DiscoveredChart, dict[str, Any]]:
    meta = _yaml_file(files, _join(base, "Chart.yaml"))
    if not isinstance(meta, Mapping) or not meta.get("name"):
        raise ChartReadError(f"{_join(base, 'Chart.yaml')} has no chart name.")
    defaults = _yaml_file(files, _join(base, "values.yaml"))
    values = dict(defaults) if isinstance(defaults, Mapping) else {}
    if parent_values is not None:
        values = deep_merge(values, parent_values)
    if override is not None:
        values = deep_merge(values, override)

    deps: list[Any] = list(meta.get("dependencies") or [])
    req = _yaml_file(files, _join(base, "requirements.yaml"))  # apiVersion v1 charts
    if isinstance(req, Mapping):
        deps += list(req.get("dependencies") or [])
    dep_by_name = {str(d.get("name")): d for d in deps if isinstance(d, Mapping) and d.get("name")}

    subcharts: list[DiscoveredChart] = []
    if depth < MAX_DEPTH:
        for sub_files, sub_base, label in _packaged_subcharts(files, base):
            sub_meta = _yaml_file(sub_files, _join(sub_base, "Chart.yaml"))
            if not isinstance(sub_meta, Mapping) or not sub_meta.get("name"):
                continue
            name = str(sub_meta["name"])
            dep = dep_by_name.get(name, {})
            alias = str(dep["alias"]) if dep.get("alias") else None
            key = alias or name
            scoped = values.get(key)
            condition = str(dep["condition"]) if dep.get("condition") else None
            sub, _ = _chart(
                sub_files,
                sub_base,
                path=_join(path, "charts", label),
                parent_values=scoped if isinstance(scoped, Mapping) else {},
                override=None,
                depth=depth + 1,
            )
            subcharts.append(
                sub.model_copy(
                    update={
                        "alias": alias,
                        "condition": condition,
                        "enabled": _enabled(condition, values),
                    }
                )
            )
    own_values = {k: v for k, v in values.items() if k not in _subchart_keys(subcharts)}
    chart = DiscoveredChart(
        name=str(meta["name"]),
        path=path,
        version=_scalar(meta.get("version")),
        app_version=_scalar(meta.get("appVersion")),
        source_links=_links(meta),
        images=values_images(own_values, VersionProvenance.CHART_DEFAULT),
        subcharts=subcharts,
    )
    return chart, values


def _links(meta: Mapping[Any, Any]) -> list[str]:
    """Chart.yaml `sources` and `home`: hints for catalog source suggestions (D-32)."""
    raw = meta.get("sources")
    links = [s for s in raw if isinstance(s, str)] if isinstance(raw, list) else []
    home = meta.get("home")
    if isinstance(home, str):
        links.append(home)
    return [x.strip() for x in links if x.strip()]


def _subchart_keys(subcharts: list[DiscoveredChart]) -> set[str]:
    return {s.alias or s.name for s in subcharts}


def _packaged_subcharts(files: Files, base: str) -> Iterator[tuple[Files, str, str]]:
    """(files, base dir, label) for `charts/*.tgz` archives and `charts/<name>/` dirs."""
    prefix = _join(base, "charts") + "/"
    seen_dirs: set[str] = set()
    for p in sorted(files):
        if not p.startswith(prefix):
            continue
        rest = p[len(prefix) :]
        if "/" not in rest and rest.endswith((".tgz", ".tar.gz")):
            inner = _read_tar(files[p])
            yield inner, _root_dir(inner), rest.removesuffix(".tgz").removesuffix(".tar.gz")
        elif rest.count("/") == 1 and rest.endswith("/Chart.yaml"):
            d = rest.split("/", 1)[0]
            if d not in seen_dirs:
                seen_dirs.add(d)
                yield files, prefix + d, d


def _mark_overrides(chart: DiscoveredChart, defaults: DiscoveredChart) -> DiscoveredChart:
    """Images whose reference differs from the chart defaults came from imported values."""
    base = {i.path: (i.repository, i.tag, i.digest) for i in defaults.images}
    images = [
        i
        if base.get(i.path) == (i.repository, i.tag, i.digest)
        else i.model_copy(update={"provenance": VersionProvenance.HELM_VALUES})
        for i in chart.images
    ]
    default_subs = {s.path: s for s in defaults.subcharts}
    subs = [
        _mark_overrides(s, default_subs[s.path]) if s.path in default_subs else s
        for s in chart.subcharts
    ]
    return chart.model_copy(update={"images": images, "subcharts": subs})


def read_chart(archive: bytes, values_override: Mapping[str, Any] | None = None) -> DiscoveredChart:
    """The root chart and its packaged subcharts, with images from the (merged) values."""
    files = _read_tar(archive)
    base = _root_dir(files)
    defaults, _ = _chart(files, base, path="", parent_values=None, override=None, depth=0)
    if not values_override:
        return defaults
    merged, _ = _chart(files, base, path="", parent_values=None, override=values_override, depth=0)
    return _mark_overrides(merged, defaults)
