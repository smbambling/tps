"""D-73 endpoints: catalog image builds through preview → save (409), their impact warnings,
audit fields, the snapshot rebuild and the read-only build list."""

from sqlalchemy import select
from test_inventory_api import change

from tps.db.models import ImageBuildRow, ReportSnapshotRow

PREVIEW, SAVE = "/api/v1/changes/preview", "/api/v1/changes/save"


def _software(save):
    for pid, extra in {
        "python": {"display_name": "Python", "lifecycle_source": "endoflife:python"},
        "debian": {"display_name": "Debian", "operating_system": True},
        "irrd": {"display_name": "IRRd"},
    }.items():
        save("software_product", pid, {"product_id": pid, "purpose": "x"} | extra)


def _python(*builds: dict) -> dict:
    return {
        "product_id": "python-image",
        "display_name": "Python",
        "purpose": "x",
        "package_type": "image",
        "image_repository": "docker.io/library/python",
        "image_source": "external",
        "builds": list(builds),
    }


SLIM = {
    "tag": "3.12.16-slim",
    "contents": [
        {"product_id": "python", "version": "3.12.16", "provenance": "image-tag"},
        {"product_id": "debian", "version": "12", "distro": True},
    ],
}
SLIM_15 = {
    "tag": "3.12.15-slim",
    "contents": [{"product_id": "python", "version": "3.12.15"}],
}


def _irrd(*builds: dict) -> dict:
    return {
        "product_id": "arin-irrd4",
        "display_name": "arin-irrd4",
        "purpose": "IRRd",
        "package_type": "image",
        "image_repository": "harbor.example.com/arin/arin-irrd4",
        "image_source": "custom",
        "builds": list(builds),
    }


def _custom(tag: str, base: str, irrd: str, when: str | None = None) -> dict:
    return {
        "tag": tag,
        "base_build": {"product_id": "python-image", "tag": base},
        "added_software": [{"product_id": "irrd", "version": irrd}],
        "build_date": when,
    }


def _ok(client, target_id, payload, base=0):
    r = client.post(SAVE, json=change("software_product", target_id, payload, base=base))
    assert r.status_code == 200, r.text
    return r.json()


def test_builds_save_with_a_revision_check_and_audit(client, save, db):
    _software(save)
    before = db.scalar(select(ReportSnapshotRow.generated_at))
    preview = client.post(PREVIEW, json=change("software_product", "python-image", _python(SLIM)))
    assert preview.status_code == 200
    assert [d["path"] for d in preview.json()["diffs"] if d["path"].startswith("builds")] == [
        "builds"
    ]
    _ok(client, "python-image", _python(SLIM))
    assert db.scalar(select(ReportSnapshotRow.generated_at)) != before  # rebuilt

    stored = db.scalars(select(ImageBuildRow)).one()
    assert (stored.tag, stored.created_by, stored.updated_by) == (
        "3.12.16-slim",
        "local-user",
        "local-user",
    )
    got = client.get("/api/v1/products/python-image").json()
    assert got["image_source"] == "external"
    assert got["builds"][0]["contents"][1] == {
        "product_id": "debian",
        "version": "12",
        "distro": True,
        "provenance": "manual",
    }

    two = _python(SLIM, SLIM_15)
    diffs = client.post(
        PREVIEW, json=change("software_product", "python-image", two, base=1)
    ).json()["diffs"]
    assert [(d["path"], d["change_type"]) for d in diffs] == [("builds[3.12.15-slim]", "added")]
    _ok(client, "python-image", two, base=1)
    stale = client.post(SAVE, json=change("software_product", "python-image", two, base=1))
    assert stale.status_code == 409

    # Software products keep the default source and no builds.
    py = client.get("/api/v1/products/python").json()
    assert py["image_source"] == "external" and py["builds"] == []


def test_custom_builds_and_the_build_list(client, save):
    _software(save)
    _ok(client, "python-image", _python(SLIM, SLIM_15))
    _ok(
        client,
        "arin-irrd4",
        _irrd(
            _custom("2026.12.1", "3.12.16-slim", "4.2.9", "2026-12-01"),
            _custom("2026.11.3", "3.12.15-slim", "4.2.8"),
        ),
    )
    out = {b["reference"]: b for b in client.get("/api/v1/images/builds").json()}
    assert list(out) == [
        "arin-irrd4:2026.12.1",
        "arin-irrd4:2026.11.3",
        "python:3.12.16-slim",
        "python:3.12.15-slim",
    ]
    iad = out["arin-irrd4:2026.12.1"]
    assert iad["source"] == "custom" and iad["build_date"] == "2026-12-01"
    assert [
        (c["product_name"], c["version"], c["origin"], c["from_build"]) for c in iad["contents"]
    ] == [
        ("Python", "3.12.16", "base", "python:3.12.16-slim"),
        ("Debian", "12", "base", "python:3.12.16-slim"),
        ("IRRd", "4.2.9", "added", "arin-irrd4:2026.12.1"),
    ]


def test_build_warnings(client, save):
    _software(save)
    _ok(client, "python-image", _python(SLIM, SLIM_15))
    _ok(client, "arin-irrd4", _irrd(_custom("2026.12.1", "3.12.16-slim", "4.2.9")))

    # A base build in use: the change shows in arin-irrd4 (a warning).
    changed = _python(SLIM | {"digest": "sha256:abc"}, SLIM_15)
    impacts = client.post(
        PREVIEW, json=change("software_product", "python-image", changed, base=1)
    ).json()["impacts"]
    assert [(i["code"], i["severity"], i["affected_ids"]) for i in impacts] == [
        ("base_build_in_use", "warning", ["arin-irrd4"])
    ]

    # A build removed while referenced blocks, and so does removing the product.
    gone = client.post(
        SAVE, json=change("software_product", "python-image", _python(SLIM_15), base=1)
    )
    assert gone.status_code == 422
    codes = [i["code"] for i in gone.json()["detail"]["preview"]["impacts"]]
    assert "build_in_use" in codes
    removed = client.post(
        PREVIEW, json=change("software_product", "python-image", op="remove", base=1)
    ).json()
    assert [i["code"] for i in removed["impacts"]] == ["build_in_use"]
    # A software product inside a build can't be removed.
    deb = client.post(PREVIEW, json=change("software_product", "debian", op="remove", base=1))
    assert [(i["code"], i["affected_ids"]) for i in deb.json()["impacts"]] == [
        ("product_in_build", ["python-image"])
    ]

    # Contents differing from what the tag names (D-70) warn; an unknown base blocks.
    differs = _python(
        SLIM,
        SLIM_15,
        {
            "tag": "3.12.17-slim-bookworm",
            "contents": [{"product_id": "python", "version": "3.12.9"}],
        },
    )
    impacts = client.post(
        PREVIEW, json=change("software_product", "python-image", differs, base=1)
    ).json()["impacts"]
    msg = next(i for i in impacts if i["code"] == "build_contents_differ_from_tag")["message"]
    assert (
        "python:3.12.17-slim-bookworm's tag names Python 3.12.17; the build records 3.12.9" in msg
    )
    assert any(i["code"] == "build_distro_unknown" for i in impacts)

    unknown = _irrd(_custom("2026.12.1", "3.12.99-slim", "4.2.9"))
    impacts = client.post(
        PREVIEW, json=change("software_product", "arin-irrd4", unknown, base=1)
    ).json()["impacts"]
    assert [(i["code"], i["severity"]) for i in impacts][0] == (
        "build_ref_unknown",
        "blocking",
    )


def test_a_cycle_blocks_and_source_fields_are_dropped(client, save):
    _software(save)
    _ok(client, "python-image", _python(SLIM))
    base = {
        "product_id": "company-base",
        "display_name": "company-base",
        "purpose": "x",
        "package_type": "image",
        "image_repository": "harbor.example.com/arin/company-base",
        "image_source": "custom",
        "builds": [
            {
                "tag": "1",
                "base_build": {"product_id": "python-image", "tag": "3.12.16-slim"},
            }
        ],
    }
    _ok(client, "company-base", base)
    _ok(
        client,
        "arin-irrd4",
        _irrd({"tag": "1", "base_build": {"product_id": "company-base", "tag": "1"}}),
    )
    loop = base | {"builds": [{"tag": "1", "base_build": {"product_id": "arin-irrd4", "tag": "1"}}]}
    r = client.post(PREVIEW, json=change("software_product", "company-base", loop, base=1)).json()
    assert [i["code"] for i in r["impacts"] if i["severity"] == "blocking"] == ["build_cycle"]

    flipped = _python(SLIM | {"base_build": {"product_id": "x", "tag": "1"}})
    r = client.post(PREVIEW, json=change("software_product", "python-image", flipped, base=1))
    codes = [i["code"] for i in r.json()["impacts"]]
    assert "build_fields_no_longer_apply" in codes and "build_ref_unknown" not in codes


def test_version_variables_save_with_audit_and_an_odd_name_warns(client, save, db):
    """D-84: the image product's variable per content, preview → save."""
    from tps.db.models import SoftwareProductRow

    _software(save)
    _ok(client, "python-image", _python(SLIM))
    odd = _python(SLIM) | {"version_variables": {"python": "PYVER"}}
    impacts = client.post(
        PREVIEW, json=change("software_product", "python-image", odd, base=1)
    ).json()["impacts"]
    (warn,) = [i for i in impacts if i["code"] == "version_variable_name"]
    assert warn["severity"] == "warning" and "PYVER (Python) is never read" in warn["message"]
    good = _python(SLIM) | {"version_variables": {"python": "PYTHON_VERSION"}}
    impacts = client.post(
        PREVIEW, json=change("software_product", "python-image", good, base=1)
    ).json()["impacts"]
    assert not [i for i in impacts if i["code"] == "version_variable_name"]
    _ok(client, "python-image", good, base=1)
    row = db.get(SoftwareProductRow, "python-image")
    db.refresh(row)
    assert row.version_variables == {"python": "PYTHON_VERSION"}
    assert row.updated_by == "local-user" and row.revision == 2
    stale = client.post(SAVE, json=change("software_product", "python-image", good, base=1))
    assert stale.status_code == 409
