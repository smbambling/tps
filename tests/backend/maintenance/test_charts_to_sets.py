from tps.maintenance.charts_to_sets import Chart, plan


def chart(cid: str, iid: str, version: str = "4.4.4", ns: str = "irrd") -> Chart:
    return Chart(cid, iid, "ingress-nginx", version, "ingress-nginx", ns, None)


INST = [("sea", "SEA", "shared"), ("iad", "IAD", "shared")]


def test_charts_move_onto_their_set():
    p = plan([("sea", "SEA", "own")], [chart("c1", "sea")], {"own": "Own"}, {"own"})
    assert p.chart_profile == {"c1": "own"}
    assert not p.new_profiles and not p.instance_profile and not p.drop_charts


def test_equal_charts_on_sharing_instances_keep_one_copy():
    p = plan(
        INST, [chart("c1", "sea"), chart("c2", "iad")], {"shared": "S"}, {"shared"}
    )
    assert p.chart_profile == {"c1": "shared"}
    assert p.drop_charts == ["c2"]
    assert p.owner_remap == {("shared", "c2"): "c1"}
    assert not p.new_profiles


def test_different_charts_split_the_set_so_each_instance_keeps_what_it_had():
    p = plan(INST, [chart("c1", "sea")], {"shared": "IRRd"}, {"shared"})
    assert p.chart_profile == {"c1": "shared"}
    assert p.instance_profile == {"iad": "shared-iad"}
    assert p.new_profiles == {"shared-iad": ("shared", "IRRd (IAD)", set())}
    # The original set loses nothing of SEA's; IAD's copy takes no chart software.
    assert not any(p.drop_owned.values())


def test_a_split_group_takes_its_own_charts_software():
    charts = [chart("c1", "sea"), chart("c2", "iad", version="4.5.0")]
    p = plan(INST, charts, {"shared": "S"}, {"shared", "shared-iad"})
    assert p.new_profiles == {"shared-iad-2": ("shared", "S (IAD)", {"c2"})}
    assert p.chart_profile == {"c1": "shared", "c2": "shared-iad-2"}
    assert dict(p.drop_owned) == {"shared": {"c2"}}
