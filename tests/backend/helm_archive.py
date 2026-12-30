"""Build Helm chart archives in memory for tests (no binary fixtures)."""

import io
import tarfile

import yaml


def tgz(files: dict[str, bytes | str]) -> bytes:
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w:gz") as tar:
        for name, data in files.items():
            raw = data.encode() if isinstance(data, str) else data
            info = tarfile.TarInfo(name)
            info.size = len(raw)
            tar.addfile(info, io.BytesIO(raw))
    return buf.getvalue()


def chart(
    name: str,
    version: str,
    app_version: str | None = None,
    values: dict | None = None,
    *,
    dependencies: list[dict] | None = None,
    subcharts: dict[str, bytes] | None = None,
    extra: dict[str, bytes | str] | None = None,
) -> bytes:
    meta = {"apiVersion": "v2", "name": name, "version": version}
    if app_version:
        meta["appVersion"] = app_version
    if dependencies:
        meta["dependencies"] = dependencies
    files: dict[str, bytes | str] = {f"{name}/Chart.yaml": yaml.safe_dump(meta)}
    if values is not None:
        files[f"{name}/values.yaml"] = yaml.safe_dump(values)
    files[f"{name}/templates/deployment.yaml"] = "{{ .Values.never.rendered }}"
    for sub_name, data in (subcharts or {}).items():
        files[f"{name}/charts/{sub_name}.tgz"] = data
    for path, data in (extra or {}).items():
        files[f"{name}/{path}"] = data
    return tgz(files)


def sample_chart() -> bytes:
    """`irrd` 2.1.0 (app 4.4.2) with a packaged postgresql subchart and a redis alias."""
    pg = chart(
        "postgresql",
        "15.5.0",
        "16.2.0",
        {
            "image": {
                "registry": "docker.io",
                "repository": "bitnami/postgresql",
                "tag": "16.2.0",
            }
        },
    )
    redis = chart(
        "redis", "19.0.0", "7.2.4", {"image": {"repository": "redis", "tag": "7.2.4"}}
    )
    return chart(
        "irrd",
        "2.1.0",
        "4.4.2",
        {
            "image": {"repository": "ghcr.io/irrd/irrd", "tag": "4.4.2"},
            "sidecar": {"image": "nginx:1.25.3"},
            "postgresql": {"enabled": True},
            "cache": {"enabled": False},
        },
        dependencies=[
            {
                "name": "postgresql",
                "version": "15.5.0",
                "condition": "postgresql.enabled",
            },
            {
                "name": "redis",
                "version": "19.0.0",
                "alias": "cache",
                "condition": "cache.enabled",
            },
        ],
        subcharts={"postgresql-15.5.0": pg, "redis-19.0.0": redis},
    )
