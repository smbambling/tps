import pytest

from tps.domain import versions as v


@pytest.mark.parametrize(
    ("text", "numbers", "pre"),
    [
        ("15.2", (15, 2), False),
        ("v1.30.4+k3s2", (1, 30, 4), False),
        ("V2.9.3", (2, 9, 3), False),
        ("1.28.0-rc1+rke2r1", (1, 28, 0), True),
        ("4.20.1+build.7", (4, 20, 1), False),
    ],
)
def test_parse(text, numbers, pre):
    parsed = v.parse(text)
    assert parsed is not None and (parsed.numbers, parsed.prerelease) == (numbers, pre)


@pytest.mark.parametrize("text", [None, "", "latest", "release-1.2", "1.2.3.4.5.6.7"])
def test_unparseable(text):
    assert v.parse(text) is None


@pytest.mark.parametrize(
    ("lo", "hi"),
    [
        ("15.2", "15.20"),
        ("1.28", "1.28.1"),
        ("v1.30.4+k3s1", "v1.30.4+k3s2"),  # distro revisions are comparable
        ("v1.30.4+k3s9", "v1.30.5+k3s1"),
    ],
)
def test_ordering(lo, hi):
    assert v.parse(lo).key < v.parse(hi).key


def test_padding_makes_short_and_long_forms_equal():
    assert v.parse("1.28").key == v.parse("1.28.0").key


@pytest.mark.parametrize(
    ("line", "prefix"),
    [("15", (15,)), ("1.30", (1, 30)), ("2.9.x", (2, 9)), ("x", None)],
)
def test_line_prefix(line, prefix):
    assert v.line_prefix(line) == prefix


def test_in_line():
    assert v.in_line(v.parse("15.20"), (15,))
    assert not v.in_line(v.parse("16.1"), (15,))
    assert v.in_line(v.parse("2"), (2, 0))
