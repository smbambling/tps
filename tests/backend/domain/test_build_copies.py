"""D-86: an overwritten tag recorded as several builds, told apart by digest; an empty
build read from the image's build steps, with contents to add."""

from datetime import date

from report_fixtures import NOW, PRODUCTS, platform, product, release, service, snap

from tps.domain import builds, changes, image_config, image_tags, report
from tps.domain.evaluate import EvidenceIndex
from tps.schemas.changesets import ChangeRequest
from tps.schemas.common import ImageSource, PackageType
from tps.schemas.evidence import (
    ImageConfigEvidence,
    ImageConfigVariable,
    ImageTag,
    ImageTagsEvidence,
)
from tps.schemas.images import ContentInside
from tps.schemas.inventory import BuildRef, ImageBuild, SoftwareProductDraft

OLD, NEW, OLDER = "sha256:aaa1" + "0" * 60, "sha256:bbb2" + "0" * 60, "sha256:ccc3" + "0" * 60
BIND_TAGS = [
    ImageTag(name="9.21", pushed_on=date(2026, 12, 16), digest="sha256:921"),
    ImageTag(name="9.18", pushed_on=date(2026, 12, 16), digest=NEW),
]


def tags_ev(tags=BIND_TAGS) -> ImageTagsEvidence:
    return ImageTagsEvidence(
        product_id="bind9-image",
        provider_name="Docker Hub",
        tags=list(tags),
        filters=[""],
        retrieved_at=NOW,
    )


def reading(variables=(("BIND9_VERSION", "9.18.50"),), digest=NEW) -> ImageConfigEvidence:
    return ImageConfigEvidence(
        product_id="bind9-image",
        tag="9.18",
        digest=digest,
        platform="linux/amd64",
        variables=[ImageConfigVariable(name=n, value=v, instruction="ARG") for n, v in variables],
        distro_checked=True,
        provider_name="Docker Hub",
        retrieved_at=NOW,
    )


def _build(digest: str | None, version: str | None = None) -> dict:
    contents = [{"product_id": "bind9", "version": version}] if version else []
    return {"tag": "9.18", "digest": digest, "contents": contents}


BIND9 = product(
    "bind9", "bind9", lifecycle_source="endoflife:bind-9", release_source="endoflife:bind-9"
)


def bind_image(*copies: dict) -> SoftwareProductDraft:
    return product(
        "bind9-image",
        "bind9",
        "image",
        image_repository="docker.io/internetsystemsconsortium/bind9",
        builds=list(copies),
    )


TWO = bind_image(_build(OLD, "9.18.20"), _build(NEW, "9.18.50"))


# --- 1. A build is its tag and, when needed, its digest ---


def test_two_copies_with_digests_pass_without_digests_block():
    soft = frozenset({"bind9"})
    assert builds.problems(TWO, builds.catalog([TWO]), soft, {}) == []
    bare = bind_image(_build(None, "9.18.20"), _build(None, "9.18.50"))
    (p,) = builds.problems(bare, builds.catalog([bare]), soft, {})
    assert p.code == "build_tag_twice"
    assert p.message == "9.18 is recorded twice: give each copy its digest."
    same = bind_image(_build(OLD, "9.18.20"), _build(OLD.upper(), "9.18.50"))
    assert [p.code for p in builds.problems(same, builds.catalog([same]), soft, {})] == [
        "build_tag_twice"
    ]


def test_a_unique_tag_needs_no_digest_and_ignores_a_references_digest():
    one = bind_image(_build(None, "9.18.20"))
    cat = builds.catalog([one])
    assert builds.problems(one, cat, frozenset({"bind9"}), {}) == []
    k = cat.resolve(BuildRef(product_id="bind9-image", tag="9.18", digest=OLD))
    assert k == builds.Key("bind9-image", "9.18") and k in cat.builds
    assert builds.label(k) == "9.18"


def test_copies_are_keyed_and_labelled_by_digest():
    cat = builds.catalog([TWO])
    first = builds.Key("bind9-image", "9.18", OLD)
    assert set(cat.builds) == {first, builds.Key("bind9-image", "9.18", NEW)}
    assert cat.resolve(BuildRef(product_id="bind9-image", tag="9.18")) == first
    assert cat.at_text("bind9-image", f"9.18@{NEW}").digest == NEW
    assert builds.shown(first, {"bind9-image": "bind9"}) == "bind9:9.18 @ sha256:aaa100000000…"
    views = builds.views([BIND9, TWO])
    assert [(v.label, v.digest) for v in views] == [
        ("9.18 @ sha256:aaa100000000…", OLD),
        ("9.18 @ sha256:bbb200000000…", NEW),
    ]


# --- 2. References name the digest ---


def _ctx(**kw) -> changes.ChangeContext:
    return changes.ChangeContext(
        team_ids=frozenset({"ops"}),
        product_ids=frozenset({"bind9", "bind9-image"}),
        platform_ids=frozenset({"vm"}),
        image_products=frozenset({"bind9-image"}),
        product_names={"bind9": "bind9", "bind9-image": "bind9"},
        software_products=frozenset({"bind9"}),
        **kw,
    )


def _save(current: SoftwareProductDraft | None, proposed: SoftwareProductDraft, ctx):
    req = ChangeRequest(
        target_type="software_product",
        target_id="bind9-image",
        operation="upsert",
        base_revision=1 if current else 0,
        payload=proposed.model_dump(mode="json", exclude={"meta"}),
    )
    return {i.code: i for i in changes.evaluate(req, current, ctx).preview.impacts}


def test_a_second_copy_warns_with_the_references_kept_on_the_first():
    one = bind_image(_build(None, "9.18.20"))
    ctx = _ctx(
        builds_catalog=builds.catalog([one]),
        build_users={
            builds.Key("bind9-image", "9.18"): ["dns-a", "dns-b", "dns-c"],
        },
    )
    out = _save(one, TWO, ctx)
    w = out["build_kept_on_first_copy"]
    assert w.severity == "warning"
    assert w.message.startswith(
        "3 services (dns-a, dns-b, dns-c) run bind9 9.18 with no digest: they stay on "
        "9.18 @ sha256:aaa100000000…."
    )
    assert not any(i.severity == "blocking" for i in out.values()), out
    # The first copy gained its digest; nothing was removed.
    assert "build_run_by_service" not in out
    # Once both copies are recorded, a later save warns no more.
    ctx = _ctx(builds_catalog=builds.catalog([TWO]), build_users=ctx.build_users)
    assert "build_kept_on_first_copy" not in _save(TWO, TWO, ctx)


def test_removing_a_copy_a_service_runs_blocks():
    ctx = _ctx(
        builds_catalog=builds.catalog([TWO]),
        build_users={builds.Key("bind9-image", "9.18", NEW): ["dns-b"]},
    )
    out = _save(TWO, bind_image(_build(OLD, "9.18.20")), ctx)
    w = out["build_run_by_service"]
    assert w.severity == "blocking" and "bind9:9.18 @ sha256:bbb200000000… is run by dns-b" in (
        w.message
    )
    # Removing the other copy keeps the reference: it names a digest still recorded.
    assert "build_run_by_service" not in _save(TWO, bind_image(_build(NEW, "9.18.50")), ctx)


def test_an_unknown_digest_blocks():
    s = service(
        "dns",
        {"prof": []},
        [("dns-a", "vm", "prof")],
        images={"prof": ("bind9-image", "9.18", OLDER)},
    )
    req = ChangeRequest(
        target_type="service",
        target_id="dns",
        operation="upsert",
        base_revision=0,
        payload=s.model_dump(mode="json", exclude={"meta"}),
    )
    ctx = _ctx(builds_catalog=builds.catalog([TWO]))
    impacts = {i.code: i for i in changes.evaluate(req, None, ctx).preview.impacts}
    w = impacts["build_ref_unknown_digest"]
    assert w.severity == "blocking"
    assert "no copy of 9.18 records that digest" in w.message
    custom = SoftwareProductDraft(
        product_id="app",
        display_name="app",
        purpose="",
        package_type=PackageType.IMAGE,
        image_source=ImageSource.CUSTOM,
        builds=[
            ImageBuild(
                tag="1", base_build=BuildRef(product_id="bind9-image", tag="9.18", digest=OLDER)
            )
        ],
    )
    cat = builds.with_draft(builds.catalog([TWO]), custom)
    codes = [p.code for p in builds.problems(custom, cat, frozenset(), {})]
    assert codes == ["build_ref_unknown_digest"]


# --- 3. What each copy shows ---


def two_services(*copies: dict, read: ImageConfigEvidence | None = None):
    evidence = EvidenceIndex(
        releases={"bind9": [release("bind9", "9.18.50", provider_name="endoflife.date")]},
        image_tags={"bind9-image": tags_ev()},
        image_configs={("bind9-image", "9.18"): read or reading()},
    )
    image = bind_image(*copies)
    digests = [c["digest"] for c in copies]
    return snap(
        [platform("vm")],
        [
            service(
                f"dns{i}",
                {"prof": []},
                [(f"dns{i}-a", "vm", "prof")],
                images={"prof": ("bind9-image", "9.18", d)},
            )
            for i, d in enumerate(digests)
        ],
        evidence=evidence,
        products=[*PRODUCTS, BIND9, image],
    )


def test_only_the_old_copy_shows_the_repull():
    out = two_services(_build(OLD, "9.18.20"), _build(NEW, "9.18.50"))
    old, new = (s.instances[0].base_images[0] for s in out.services)
    assert old.build_label == "9.18 @ sha256:aaa100000000…"
    assert new.build_label == "9.18 @ sha256:bbb200000000…"
    assert old.ships == "bind9 9.18.50" and old.same_line_update
    assert "Re-pull 9.18: ships bind9 9.18.50" in (old.currency_note or "")
    assert new.ships is None and not new.same_line_update
    # Each copy is its own reference row: instances on different copies count apart.
    assert old.installation_id != new.installation_id


def test_the_image_counts_once_however_many_copies_need_a_repull():
    out = two_services(_build(OLD, "9.18.20"), _build(OLDER, "9.18.30"), _build(NEW, "9.18.50"))
    rows = [r for r in report.software_rows(out, team_id=None) if r.product_id == "bind9-image"]
    (row,) = rows
    assert sum(1 for u in row.installations if u.installation.same_line_update) == 2
    # Software rows name each copy by its digest, so copies never merge.
    versions = {u.installation.recorded_version for u in row.installations}
    assert "9.18 @ sha256:aaa100000000…" in versions
    records = [report.software_record(r) for r in report.software_rows(out, team_id=None)]
    cards = {c.status: c for c in report.summary_cards(records)}
    assert cards["update"].names.count("bind9") == 1


def test_a_copy_with_no_digest_behaves_as_today():
    one = bind_image(_build(None, "9.18.20"))
    out = snap(
        [platform("vm")],
        [
            service(
                "dns",
                {"prof": []},
                [("dns-a", "vm", "prof")],
                images={"prof": ("bind9-image", "9.18")},
            )
        ],
        evidence=EvidenceIndex(
            image_tags={"bind9-image": tags_ev()},
            image_configs={("bind9-image", "9.18"): reading()},
        ),
        products=[*PRODUCTS, BIND9, one],
    )
    (b,) = out.services[0].instances[0].base_images
    assert b.ships == "bind9 9.18.50" and b.build_label is None


def test_refresh_reads_a_tag_once_however_many_copies_record_it():
    image = bind_image(_build(OLD, "9.18.20"), _build(NEW, "9.18.50"))
    old_read = reading(digest="sha256:before")
    reads = image_config.config_reads(
        [image], {"bind9-image": tags_ev()}, {("bind9-image", "9.18"): old_read}
    )
    assert [(r.tag, r.digest, r.version) for r in reads] == [("9.18", NEW, True)]


# --- 4. An empty build is read too ---


def test_an_empty_versioned_build_is_read():
    ev = tags_ev()
    assert image_tags.needs_config_read("9.18", [], ev, None)
    assert image_tags.needs_config_read("9.18", [None], ev, None)
    assert not image_tags.needs_config_read("9.18", [], ev, NEW)  # the digest is unchanged
    pinned = tags_ev([*BIND_TAGS, ImageTag(name="9.18.50", digest=NEW)])
    assert not image_tags.needs_config_read("9.18", [], pinned, None)  # pin instead
    assert image_config.pin_suggestion("9.18", [], pinned) is not None
    reads = image_config.config_reads([bind_image(_build(None))], {"bind9-image": ev}, {})
    assert [(r.tag, r.version) for r in reads] == [("9.18", True)]


# --- 5. A reading suggests contents to add ---

CATALOG = {
    "bind9": ("bind9", ("endoflife:bind-9",)),
    "debian": ("Debian", ("endoflife:debian",)),
}


def test_bind9_version_suggests_adding_bind9_and_gosu_is_not_in_the_catalog():
    read = reading((("BIND9_VERSION", "9.18.50"), ("GOSU_VERSION", "1.17")))
    p, gosu = image_config.editor_proposals("9.18", read, [], CATALOG, {})
    # D-86 (5, revised): a variable matching no product is listed to add in the Catalog.
    assert (gosu.product_id, gosu.product_name, gosu.version, gosu.state) == (
        None,
        "gosu",
        "1.17",
        "not_in_catalog",
    )
    assert (p.product_id, p.version, p.state, p.variable) == (
        "bind9",
        "9.18.50",
        "new",
        "BIND9_VERSION",
    )
    assert p.existing_installation_id is None
    assert p.reason.startswith("ARG BIND9_VERSION=9.18.50 in 9.18's build steps")


def test_contents_to_add_beside_versions_for_contents_inside():
    read = reading((("BIND9_VERSION", "9.18.50"), ("DEBIAN_VERSION", "13.2")))
    inside = [ContentInside(installation_id="c0", product_id="bind9", recorded_version="9.18.20")]
    got = image_config.editor_proposals("9.18", read, inside, CATALOG, {})
    assert [(p.product_id, p.state) for p in got] == [("bind9", "differs"), ("debian", "new")]
    # A named variable wins over a guess, and an ambiguous guess is never offered.
    read = reading((("NAMED_VERSION", "9.18.50"),))
    named = image_config.editor_proposals("9.18", read, [], CATALOG, {"bind9": "NAMED_VERSION"})
    assert [(p.product_id, p.variable) for p in named] == [("bind9", "NAMED_VERSION")]
    twins = {**CATALOG, "bind-9": ("BIND 9", ())}
    assert image_config.editor_proposals("9.18", reading(), [], twins, {}) == []


def test_a_new_image_lists_bind9_as_not_in_the_catalog_until_it_is_added():
    read = reading((("BIND9_VERSION", "9.18.50"),))
    (p,) = image_config.editor_proposals("9.18", read, [], {}, {})
    assert (p.product_id, p.product_name, p.variable, p.state) == (
        None,
        "bind9",
        "BIND9_VERSION",
        "not_in_catalog",
    )
    # A variable the image names for a product, or one its name guesses, is never listed.
    named = image_config.editor_proposals("9.18", read, [], CATALOG, {"bind9": "NAMED_VERSION"})
    assert named == []


def test_a_digest_pasted_as_the_hint_commands_print_it_is_stored_bare():

    d = "sha256:aaa1" + "0" * 60
    for text in (
        f"internetsystemsconsortium/bind9@{d.upper()}",
        f"docker.io/internetsystemsconsortium/bind9@{d}",
        f" docker-pullable://internetsystemsconsortium/bind9@{d} ",
        d,
    ):
        assert ImageBuild(tag="9.18", digest=text).digest == d
        assert BuildRef(product_id="bind9-image", tag="9.18", digest=text).digest == d
    assert ImageBuild(tag="9.18", digest="  ").digest is None
