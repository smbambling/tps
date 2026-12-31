"""Customer-facing chips on Services (after M67): rows only, counts for every other filter."""

from report_fixtures import platform, service, snap

from tps.domain import report


def _snap():
    def svc(sid: str, facing: str, team: str = "ops"):
        return service(
            sid, {"p": []}, [(f"{sid}-i", "host", "p")], team_id=team, customer_facing=facing
        )

    return snap(
        [platform("host")],
        [svc("a", "yes"), svc("b", "yes", "net"), svc("c", "no"), svc("d", "not_assessed")],
    )


def test_counts_yes_first_and_unused_left_out():
    v = report.services_view(_snap(), team_id=None, page=1, page_size=50)
    assert v.customer_facing_counts == {"yes": 2, "no": 1, "not_assessed": 1}
    assert list(v.customer_facing_counts) == ["yes", "no", "not_assessed"]
    net = report.services_view(_snap(), team_id="net", page=1, page_size=50)
    assert net.customer_facing_counts == {"yes": 1}


def test_the_filter_narrows_rows_only_and_keeps_its_counts():
    s = _snap()
    full = report.services_view(s, team_id=None, page=1, page_size=50)
    v = report.services_view(s, team_id=None, page=1, page_size=50, customer_facing="yes")
    assert {r.service_id for r in v.rows} == {"a", "b"}
    assert v.customer_facing == "yes"
    assert v.customer_facing_counts == full.customer_facing_counts
    assert (v.summary, v.service_rollup) == (full.summary, full.service_rollup)
    q = report.services_view(s, team_id=None, page=1, page_size=50, q="c", customer_facing="yes")
    assert q.rows == [] and q.customer_facing_counts == {"no": 1}
