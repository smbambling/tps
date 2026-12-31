"""D-86 (M74) endpoints: two copies of an overwritten tag saved by digest through preview →
save (409, audit), a service on each copy, the build list and the report's labels."""

from sqlalchemy import select
from test_inventory_api import change

from tps.db.models import ImageBuildRow

PREVIEW, SAVE = "/api/v1/changes/preview", "/api/v1/changes/save"
OLD, NEW = "sha256:aaa1" + "0" * 60, "sha256:bbb2" + "0" * 60


def _bind9(*builds: dict) -> dict:
    return {
        "product_id": "bind9-image",
        "display_name": "bind9",
        "purpose": "DNS",
        "package_type": "image",
        "image_repository": "docker.io/internetsystemsconsortium/bind9",
        "builds": list(builds),
    }


def _copy(digest: str | None, version: str) -> dict:
    return {
        "tag": "9.18",
        "digest": digest,
        "contents": [{"product_id": "bind9", "version": version}],
    }


def _service(sid: str, digest: str | None = None) -> dict:
    image = {"product_id": "bind9-image", "tag": "9.18"} | ({"digest": digest} if digest else {})
    return {
        "service_id": sid,
        "display_name": sid,
        "component_profiles": [
            {
                "profile_id": f"{sid}-software",
                "display_name": "Default",
                "containers": [{"name": "bind9", "image": image}],
                "installations": [],
            }
        ],
        "instances": [
            {
                "instance_id": f"{sid}-instance",
                "display_name": sid,
                "hosting_platform_id": "vm-host-vm",
                "component_profile_id": f"{sid}-software",
            }
        ],
    }


def _impacts(resp) -> dict[str, dict]:
    body = resp.json()
    impacts = body["impacts"] if "impacts" in body else body["detail"]["preview"]["impacts"]
    return {i["code"]: i for i in impacts}


def test_two_copies_by_digest_and_a_service_on_each(client, save, db):
    save(
        "software_product",
        "bind9",
        {"product_id": "bind9", "display_name": "bind9", "purpose": "x"},
    )
    save("software_product", "bind9-image", _bind9(_copy(None, "9.18.20")))
    save(
        "platform",
        "vm-host-vm",
        {
            "platform_id": "vm-host-vm",
            "display_name": "VM host",
            "category": "vm",
            "platform_model": "layered",
        },
    )
    save("service", "dns-a", _service("dns-a"))
    first = db.scalars(select(ImageBuildRow)).one()
    created = first.created_at

    two = _bind9(_copy(OLD, "9.18.20"), _copy(NEW, "9.18.50"))
    bare = _bind9(_copy(None, "9.18.20"), _copy(None, "9.18.50"))
    blocked = client.post(PREVIEW, json=change("software_product", "bind9-image", bare, base=1))
    assert _impacts(blocked)["build_tag_twice"]["severity"] == "blocking"

    preview = client.post(PREVIEW, json=change("software_product", "bind9-image", two, base=1))
    assert preview.status_code == 200
    paths = [(d["path"], d["change_type"]) for d in preview.json()["diffs"]]
    assert paths == [
        ("builds[9.18 @ sha256:aaa100000000…].digest", "modified"),
        ("builds[9.18 @ sha256:bbb200000000…]", "added"),
    ]
    kept = _impacts(preview)["build_kept_on_first_copy"]
    assert kept["severity"] == "warning"
    assert "1 service (dns-a) runs bind9 9.18 with no digest: it stays on" in kept["message"]

    saved = client.post(SAVE, json=change("software_product", "bind9-image", two, base=1))
    assert saved.status_code == 200, saved.text
    rows = db.scalars(select(ImageBuildRow).order_by(ImageBuildRow.position)).all()
    assert [(r.tag, r.digest, r.updated_by) for r in rows] == [
        ("9.18", OLD, "local-user"),
        ("9.18", NEW, "local-user"),
    ]
    assert rows[0].pk == first.pk and rows[0].created_at == created  # the copy kept its row
    stale = client.post(SAVE, json=change("software_product", "bind9-image", two, base=1))
    assert stale.status_code == 409

    # A second service runs the new copy by its digest; an unknown digest blocks.
    unknown = client.post(PREVIEW, json=change("service", "dns-b", _service("dns-b", "sha256:9")))
    assert _impacts(unknown)["build_ref_unknown_digest"]["severity"] == "blocking"
    ok = client.post(SAVE, json=change("service", "dns-b", _service("dns-b", NEW)))
    assert ok.status_code == 200, ok.text
    stored = client.get("/api/v1/services/dns-b").json()
    assert stored["component_profiles"][0]["containers"][0]["image"] == {
        "product_id": "bind9-image",
        "tag": "9.18",
        "digest": NEW,
    }

    listed = client.get("/api/v1/images/builds").json()
    assert [(b["label"], b["digest"]) for b in listed] == [
        ("9.18 @ sha256:aaa100000000…", OLD),
        ("9.18 @ sha256:bbb200000000…", NEW),
    ]
    labels = {
        sid: client.get(f"/api/v1/report/services/{sid}").json()["service"]["instances"][0][
            "base_images"
        ][0]["build_label"]
        for sid in ("dns-a", "dns-b")
    }
    assert labels == {
        "dns-a": "9.18 @ sha256:aaa100000000…",
        "dns-b": "9.18 @ sha256:bbb200000000…",
    }

    # Removing the copy dns-b runs blocks.
    one = _bind9(_copy(OLD, "9.18.20"))
    gone = client.post(PREVIEW, json=change("software_product", "bind9-image", one, base=2))
    assert "dns-b" in _impacts(gone)["build_run_by_service"]["message"]
