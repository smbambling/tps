from tps.domain import environments as env
from tps.schemas.environments import EnvironmentInstance
from tps.schemas.inventory import ServiceDraft, ServiceInstance


def inst(iid: str, service: str = "irrd") -> EnvironmentInstance:
    return EnvironmentInstance(
        service_id=service,
        service_name=service.upper(),
        instance_id=iid,
        instance_name=iid.upper(),
    )


def draft(*envs: str | None) -> ServiceDraft:
    return ServiceDraft(
        service_id="irrd",
        display_name="IRRD",
        instances=[
            ServiceInstance(
                instance_id=f"i{n}",
                display_name=f"I{n}",
                hosting_platform_id="vm",
                component_profile_id="p",
                environment=e,
            )
            for n, e in enumerate(envs)
        ],
    )


def test_list_edit_blocks_case_insensitive_duplicates_and_removing_a_used_value():
    p = env.list_preview(
        current=["production", "staging"],
        proposed=[" production ", "Production", "test"],
        base_revision=1,
        uses={"staging": [inst("sea")]},
    )
    codes = {i.code: i for i in p.impacts}
    assert set(codes["duplicate_environment"].affected_ids) == {
        "production",
        "Production",
    }
    used = codes["environment_in_use"]
    assert used.severity == "blocking" and "IRRD SEA" in used.message
    assert p.diffs[0].new_value == ["production", "Production", "test"]


def test_removing_an_unused_value_is_fine():
    p = env.list_preview(current=["a", "b"], proposed=["a"], base_revision=1, uses={})
    assert not p.is_blocked and p.diffs


def test_a_new_unlisted_value_blocks_but_a_saved_one_only_warns():
    listed = ["production"]
    new = env.unknown_environments(draft("prod"), listed)
    assert [(i.code, i.severity) for i in new] == [("unknown_environment", "blocking")]
    kept = env.unknown_environments(draft("prod"), listed, current=draft("prod"))
    assert [(i.code, i.severity) for i in kept] == [("unlisted_environment", "warning")]
    assert env.unknown_environments(draft("production", None), listed) == []


def test_replace_moves_every_user_and_needs_a_list_target():
    uses = {"prod": [inst("sea"), inst("edge", "ingress")]}
    p = env.replace_preview(
        from_value="prod", to_value="production", values=["production"], uses=uses
    )
    assert not p.is_blocked
    assert [d.path for d in p.diffs] == [
        "services[irrd].instances[sea].environment",
        "services[ingress].instances[edge].environment",
    ]
    assert "2 instances in INGRESS, IRRD" in p.impacts[0].message
    bad = env.replace_preview(
        from_value="prod", to_value="prd", values=["production"], uses=uses
    )
    assert {i.code for i in bad.impacts if i.severity == "blocking"} == {
        "unknown_environment"
    }


def test_in_use_lists_list_values_first_then_the_others():
    uses = {"prod": [inst("a")], "staging": [inst("b")], "production": [inst("c")]}
    out = env.in_use(uses, ["production", "staging"])
    assert [(u.value, u.on_list) for u in out] == [
        ("production", True),
        ("staging", True),
        ("prod", False),
    ]


def test_a_capitalisation_change_renames_a_used_value_instead_of_removing_it():
    p = env.list_preview(
        current=["production", "staging"],
        proposed=["Production", "staging"],
        base_revision=1,
        uses={"production": [inst("sea"), inst("ams", "rrdp")]},
    )
    codes = {i.code: i for i in p.impacts}
    assert set(codes) == {"environment_renamed"}
    renamed = codes["environment_renamed"]
    assert renamed.severity == "warning" and renamed.affected_ids == ["sea", "ams"]
    assert "IRRD, RRDP move from “production” to “Production”" in renamed.message
    assert [d.path for d in p.diffs][1:] == [
        "services[irrd].instances[sea].environment",
        "services[rrdp].instances[ams].environment",
    ]


def test_only_a_one_to_one_capitalisation_change_counts_as_a_rename():
    assert env.case_renames(["production"], ["Production"]) == {
        "production": "Production"
    }
    assert env.case_renames(["production"], ["prod"]) == {}
    # Two new spellings of one value: a duplicate, not a rename.
    assert env.case_renames(["production"], ["Production", "PRODUCTION"]) == {}
    # The old spelling kept: nothing renamed.
    assert env.case_renames(["production"], ["production", "Production"]) == {}
    p = env.list_preview(
        current=["production"],
        proposed=["prod"],
        base_revision=1,
        uses={"production": [inst("sea")]},
    )
    assert {i.code for i in p.impacts} == {"environment_in_use"}
