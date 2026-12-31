"""Version currency against release evidence (SPEC §5, D-7, D-39). Pure.

Only a confirmed newer stable release is an update. Which one counts is decided per
installation (D-39 `line_decision`): the newest in the installed release line when that
line is maintained, else the newest overall. Release age or count of releases behind
never matters. Missing or unparseable data → None (Gray).
"""

from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, replace
from datetime import date
from typing import NamedTuple

from tps.domain import image_config, image_tags, policy, versions
from tps.schemas.common import (
    CurrencyBand,
    EvidenceProvider,
    LineDecisionStep,
    ReleaseLineTier,
    label,
)
from tps.schemas.evidence import (
    ImageConfigEvidence,
    ImageTag,
    ImageTagsEvidence,
    ReleaseEvidence,
)
from tps.schemas.snapshot import EvaluatedInstallation, ReleaseLineActivity

# D-33: a GitHub source read from its releases feed lists only recent releases.
FEED_PROVIDER_NAME = "GitHub releases feed"
QUIET_MONTHS = 6
LIKELY_UNSUPPORTED_MONTHS = 12
# D-49: sources whose stored link is a machine index, not a page a person can read.
_NO_PAGE = frozenset(
    label(p)
    for p in (
        EvidenceProvider.HELM,
        EvidenceProvider.K3S_CHANNELS,
        EvidenceProvider.RKE2_CHANNELS,
    )
)


@dataclass(frozen=True)
class Comparison:
    update_available: bool | None
    latest: ReleaseEvidence | None


UNKNOWN = Comparison(None, None)


def scope_prefix(recorded: versions.Version, line: str | None) -> tuple[int, ...]:
    """The lifecycle version line when one matched, otherwise major.minor."""
    prefix = versions.line_prefix(line)
    if prefix and versions.in_line(recorded, prefix):
        return prefix
    return recorded.numbers[:2]


def _stable(releases: Iterable[ReleaseEvidence]) -> list[tuple[versions.Version, ReleaseEvidence]]:
    out: list[tuple[versions.Version, ReleaseEvidence]] = []
    for rel in releases:
        v = versions.parse(rel.version)
        if v is None or v.prerelease or rel.prerelease:
            continue
        out.append((v, rel))
    return out


def compare(
    recorded: str | None,
    releases: Iterable[ReleaseEvidence],
    line: str | None = None,
    *,
    same_line: bool = True,
    within: tuple[int, ...] | None = None,
) -> Comparison:
    """Newest stable release in the installed line (`same_line`), in the line `within`
    (D-40: the oldest supported or maintained newer line), or overall."""
    current = versions.parse(recorded)
    if current is None:
        return UNKNOWN
    prefix = within or (scope_prefix(current, line) if same_line else ())
    best: tuple[versions.Version, ReleaseEvidence] | None = None
    for v, rel in _stable(releases):
        if prefix and not versions.in_line(v, prefix):
            continue
        if best is None or v.key > best[0].key:
            best = (v, rel)
    if best is None:
        return UNKNOWN
    return Comparison(update_available=best[0].key > current.key, latest=best[1])


def release_page(version: str | None, releases: Iterable[ReleaseEvidence]) -> str | None:
    """D-49: the link of the release `version` from the stored evidence: its own page
    (GitHub, GitLab, endoflife.date's link), or the releases page of a source with no page
    per release (release-monitoring.org, Artifact Hub). None for an index (Helm repository,
    K3s/RKE2 channels) or no matching release. The same tag is preferred over the same
    version written differently (`v4.2.9` and `4.2.9`)."""
    target = versions.parse(version)
    if version is None or target is None:
        return None
    same: str | None = None
    for rel in releases:
        if not rel.source_url or rel.provider_name in _NO_PAGE:
            continue
        if rel.version == version:
            return rel.source_url
        parsed = versions.parse(rel.version)
        if same is None and parsed is not None and parsed.key == target.key:
            same = rel.source_url
    return same


def newest_stable(releases: Iterable[ReleaseEvidence]) -> ReleaseEvidence | None:
    """The newest stable release by version (pre-releases never count)."""
    stable = _stable(releases)
    return max(stable, key=lambda s: s[0].key)[1] if stable else None


@dataclass(frozen=True)
class OtherReleases:
    """The newest stable release in the line and overall, when newer than recorded."""

    line_label: str | None  # e.g. "7"; None when the version is unparseable
    latest_in_line: str | None  # newest stable in the release line, when newer than recorded
    newest_stable: str | None  # newest stable overall, when newer than recorded


def other_releases(
    recorded: str | None,
    releases: Iterable[ReleaseEvidence],
    line: str | None = None,
) -> OtherReleases:
    current = versions.parse(recorded)
    if current is None:
        return OtherReleases(None, None, None)
    rels = list(releases)
    prefix = scope_prefix(current, line)
    label = _label(prefix) if prefix else None  # "4.2", shown as "newest in 4.2" (D-37)

    def newer(same_line: bool) -> str | None:
        c = compare(recorded, rels, line, same_line=same_line)
        return c.latest.version if c.update_available and c.latest else None

    return OtherReleases(
        line_label=label,
        latest_in_line=newer(True),
        newest_stable=newer(False),
    )


# --- D-39: is the installed release line maintained? ---


@dataclass(frozen=True)
class LineDecision:
    """`maintained`: only updates in the line count. Otherwise the update comes from
    `target_line` (D-40: the oldest newer supported or maintained line), or from the newest
    release overall when that is None."""

    maintained: bool
    step: LineDecisionStep
    reason: str
    target_line: tuple[int, ...] | None = None


def _line_of(v: versions.Version, width: int) -> tuple[int, ...]:
    padded = v.numbers + (0,) * (width - len(v.numbers))
    return padded[:width]


def _plural(n: int, word: str) -> str:
    return f"{n} {word}" if n == 1 else f"{n} {word}s"


def line_decision(
    recorded: str | None,
    releases: Iterable[ReleaseEvidence],
    line: str | None = None,
    *,
    lifecycle_supported: bool | None = None,
    supported_lines: Iterable[str] = (),
) -> LineDecision | None:
    """Decide which release counts as the update (D-39). The first step with an answer wins:

    1. lifecycle evidence for the line (`lifecycle_supported`, None when there is none);
       ended → the oldest newer line in `supported_lines` (D-40);
    2. the line's own history: enough stable releases after its successor first shipped;
    3. the product's pattern: half or more older lines patched after their successor;
    4. too little dated history → only updates in the line count (the safe side).

    A line that isn't maintained updates to the oldest newer supported (step 1) or
    maintained (step 3) line with a newer release, else to the newest release overall.
    Never uses release age or how far behind a version is. None: unparseable version."""
    current = versions.parse(recorded)
    if current is None:
        return None
    prefix = scope_prefix(current, line)
    name = _label(prefix)
    in_line = f"only {name}.x updates count"
    stable = _stable(releases)
    newest = max(stable, key=lambda s: s[0].key) if stable else None
    newest_text = (
        f"{_shown(newest[1].version)} is the update"
        if newest and newest[0].key > current.key
        else "the newest release overall counts"
    )

    def toward(
        candidates: Iterable[tuple[int, ...]], kind: str
    ) -> tuple[tuple[int, ...] | None, str]:
        """D-40: the oldest newer candidate line with a release newer than recorded."""
        for c in sorted(set(candidates)):
            if c <= prefix:
                continue
            best = max(
                (x for x in stable if versions.in_line(x[0], c)),
                default=None,
                key=lambda x: x[0].key,
            )
            if best is not None and best[0].key > current.key:
                return c, (
                    f"{_label(c)} is the oldest {kind} line, so "
                    f"{_shown(best[1].version)} is the update"
                )
        return None, newest_text

    if lifecycle_supported is True:
        return LineDecision(
            True, LineDecisionStep.LIFECYCLE, f"Lifecycle: {name} is supported, so {in_line}"
        )
    if lifecycle_supported is False:
        prefixes = [p for p in map(versions.line_prefix, supported_lines) if p]
        target, text = toward(prefixes, "supported")
        return LineDecision(
            False,
            LineDecisionStep.LIFECYCLE,
            f"Lifecycle: {name} support has ended; {text}"
            if target
            else f"Lifecycle: {name} support has ended, so {text}",
            target,
        )

    width = len(prefix)
    lines = {_line_of(v, width) for v, _ in stable}
    if not any(ln > prefix for ln in lines):
        return LineDecision(True, LineDecisionStep.NEWEST_LINE, f"{name} is the newest line")
    thin = LineDecision(
        True,
        LineDecisionStep.THIN_HISTORY,
        f"Too little dated release history to tell whether {name} is still maintained, "
        f"so {in_line}",
    )
    if any(rel.provider_name == FEED_PROVIDER_NAME for rel in releases):
        return thin

    dated: dict[tuple[int, ...], list[date]] = {}
    for v, rel in stable:
        if rel.released_on is not None:
            dated.setdefault(_line_of(v, width), []).append(rel.released_on)
    first = {ln: min(ds) for ln, ds in dated.items()}

    def successor_first(ln: tuple[int, ...]) -> tuple[tuple[int, ...], date] | None:
        later = sorted(x for x in lines if x > ln)
        if not later or later[0] not in first:
            return None
        return later[0], first[later[0]]

    def after(ln: tuple[int, ...], since: date) -> int:
        return sum(1 for d in dated.get(ln, ()) if d > since)

    own = successor_first(prefix)
    if own is not None:
        n = after(prefix, own[1])
        if n >= policy.LINE_MAINTAINED_MIN_RELEASES:
            return LineDecision(
                True,
                LineDecisionStep.LINE_HISTORY,
                f"{name} got {_plural(n, 'release')} after {_label(own[0])} first shipped, "
                f"so {in_line}",
            )

    counted = patched = 0
    for ln in sorted(lines):
        succ = successor_first(ln)
        if succ is None:
            continue
        counted += 1
        patched += after(ln, succ[1]) > 0
    if counted == 0:
        return thin
    if patched >= counted * policy.PARALLEL_LINES_MIN_SHARE:
        return LineDecision(
            True,
            LineDecisionStep.PRODUCT_PATTERN,
            f"{patched} of {_plural(counted, 'older line')} got patches after their successor, "
            f"so {in_line}",
        )
    lead = "Only " if patched else ""
    pattern = f"{lead}{patched} of {_plural(counted, 'older line')} got a patch after its successor"
    # D-40: a newer line whose own history shows it maintained, oldest first.
    maintained_lines: list[tuple[int, ...]] = []
    for ln in lines:
        succ = successor_first(ln)
        if succ is not None and after(ln, succ[1]) >= policy.LINE_MAINTAINED_MIN_RELEASES:
            maintained_lines.append(ln)
    target, text = toward(maintained_lines, "maintained")
    return LineDecision(
        False,
        LineDecisionStep.PRODUCT_PATTERN,
        f"{pattern}; {text}" if target else f"{pattern}, so {text}",
        target,
    )


def minor_release_dates(releases: Iterable[ReleaseEvidence]) -> Mapping[tuple[int, int], date]:
    """Earliest stable release date per (major, minor): feeds the K3s/RKE2 N−2 rule."""
    out: dict[tuple[int, int], date] = {}
    for rel in releases:
        v = versions.parse(rel.version)
        if v is None or v.prerelease or rel.prerelease or rel.released_on is None:
            continue
        if len(v.numbers) < 2:
            continue
        minor = (v.numbers[0], v.numbers[1])
        if minor not in out or rel.released_on < out[minor]:
            out[minor] = rel.released_on
    return out


# --- Release line activity (D-36): a fact, never a band ---


def months_between(start: date, end: date) -> int:
    """Full calendar months from `start` to `end` (as Support ends counts them)."""
    months = (end.year - start.year) * 12 + end.month - start.month
    while months > 0 and policy.add_calendar_months(start, months) > end:
        months -= 1
    return max(months, 0)


def _shown(version: str) -> str:
    """Display text drops a leading `v` (D-37); stored values keep it."""
    return version[1:] if version[:1] in {"v", "V"} and version[1:2].isdigit() else version


def _label(prefix: tuple[int, ...]) -> str:
    return ".".join(str(n) for n in prefix)


def release_line_activity(
    recorded: str | None,
    releases: Iterable[ReleaseEvidence],
    assessment_date: date,
    line: str | None = None,
    *,
    chart: bool = False,
) -> ReleaseLineActivity | None:
    """The installed line's last dated stable release and the newest stable line.

    None when the history may be incomplete (releases feed, no dated stable release in
    the line) or the version is unparseable. A tier needs a newer stable line: Quiet line
    after 6 months without a release in the line, Likely unsupported after 12."""
    current = versions.parse(recorded)
    if current is None:
        return None
    rels = list(releases)
    if any(r.provider_name == FEED_PROVIDER_NAME for r in rels):
        return None
    prefix = scope_prefix(current, line)
    if not prefix:
        return None
    dated: list[tuple[versions.Version, ReleaseEvidence, date]] = []
    for rel in rels:
        v = versions.parse(rel.version)
        if v is None or v.prerelease or rel.prerelease or rel.released_on is None:
            continue
        dated.append((v, rel, rel.released_on))
    in_line = [d for d in dated if versions.in_line(d[0], prefix)]
    if not in_line:
        return None
    _, last, last_on = max(in_line, key=lambda d: d[0].key)
    months = months_between(last_on, assessment_date)
    width = len(prefix)
    newest = max(dated, key=lambda d: d[0].key)
    padded = newest[0].numbers + (0,) * (width - len(newest[0].numbers))
    newer_line = padded[:width] if padded[:width] > prefix else None

    tier: ReleaseLineTier | None = None
    if newer_line is not None:
        if policy.add_calendar_months(last_on, LIKELY_UNSUPPORTED_MONTHS) <= assessment_date:
            tier = ReleaseLineTier.LIKELY_UNSUPPORTED
        elif policy.add_calendar_months(last_on, QUIET_MONTHS) <= assessment_date:
            tier = ReleaseLineTier.QUIET
    name = _label(prefix)
    newest_name = _label(newer_line) if newer_line else None
    chip = note = None
    if tier is not None and newer_line is not None:
        chip = f"{name} line: no release in {months} months"
        note = (
            f"Last {name} release {_shown(last.version)} on {last_on.isoformat()} "
            f"({months} months); newest line {newest_name} ({_shown(newest[1].version)}, "
            f"{newest[2].isoformat()}). "
            "Inferred, not a vendor date. "
            + (
                "Charts have no support dates: if the project supports only its newest "
                "line, set that in the catalog."
                if chart
                else "Add support dates to confirm."
            )
        )
    return ReleaseLineActivity(
        line=name,
        last_release=last.version,
        last_release_on=last_on,
        months_since=months,
        newest_line=newest_name,
        newest_release=newest[1].version if newer_line else None,
        newest_release_on=newest[2] if newer_line else None,
        tier=tier,
        chip=chip,
        note=note,
    )


# --- D-72: an image's tag is its version ---


@dataclass(frozen=True)
class ImageCurrency:
    """A base image row's version currency from its registry's tags. Never a finding,
    band or lifecycle rule; support still comes from the contents (D-65)."""

    band: CurrencyBand = CurrencyBand.GRAY
    provider: str | None = None
    tags_url: str | None = None
    update_to: ImageTag | None = None
    newer_line: ImageTag | None = None
    tags_not_checked: str | None = None  # why, when the tags could not be compared
    update_unconfirmed: bool = False
    rebuilt: bool = False
    no_longer_rebuilt: bool = False  # M51b: the official-images list no longer builds it
    note: str | None = None
    # D-84: what a re-pull of the same tag brings, read from its build steps
    # (`bind9 9.18.50`): the build's same-line update when no newer tag is the arrow.
    ships: str | None = None
    # D-84: the content version a less precise tag stands for (`9.18` → 9.18.20): the tag
    # is that content's line.
    line_version: str | None = None


def image_currency(
    *,
    tag: str,
    recorded_digest: str | None,
    repository: str | None,
    evidence: ImageTagsEvidence | None,
    contents_have_update: bool,
    contents: Sequence[str | None] = (),
    reading: ImageConfigEvidence | None = None,
    shipped: Sequence[image_config.Shipped] = (),
) -> ImageCurrency:
    """`contents_have_update`: a content of this image has a confirmed newer version. When
    the tags can't be compared the image then counts once, unconfirmed, so no update is lost
    and a container still counts once. D-84: `contents`, the recorded versions inside it
    (a less precise tag stands for a content's line); `reading`, its tag's build steps and
    `shipped`, what they state of its contents: a newer one is the build's same-line update
    ("Re-pull 9.18: ships bind9 9.18.50") unless a newer tag is the arrow."""

    def unchecked(
        reason: str, provider: str | None = None, tags_url: str | None = None
    ) -> ImageCurrency:
        return ImageCurrency(
            provider=provider,
            tags_url=tags_url,
            tags_not_checked=reason,
            update_unconfirmed=contents_have_update,
        )

    up = image_tags.upstream(repository)
    if up is None:
        return unchecked("The catalog product names no image repository")
    if evidence is None:
        return unchecked(f"{up.name}: no tags fetched yet; run Refresh evidence", provider=up.name)
    if evidence.not_checked:
        return unchecked(evidence.not_checked, evidence.provider_name, evidence.source_url)
    line_filter = image_tags.query_filter(tag)
    if line_filter not in evidence.filters:
        what = f"-{line_filter} tags" if line_filter else "tags for this line"
        return unchecked(
            f"{up.name}: the {what} weren't fetched yet; run Refresh evidence",
            evidence.provider_name,
            evidence.source_url,
        )
    lv = image_tags.line_version(tag, contents)
    cmp = image_tags.compare(tag, evidence.tags, lv)
    gone = image_tags.no_longer_rebuilt(tag, evidence.official_tags)
    applies = reading is not None and image_tags.less_precise(tag, contents)
    read_note = image_config.note(tag, reading, shipped) if applies and reading else None
    ships = image_config.ships_text(shipped) if applies and cmp.update_to is None else None
    if not cmp.comparable:
        if ships:
            return ImageCurrency(
                band=CurrencyBand.AMBER,
                provider=evidence.provider_name,
                tags_url=evidence.source_url,
                rebuilt=image_tags.rebuilt(recorded_digest, cmp.installed),
                no_longer_rebuilt=gone,
                note=read_note,
                ships=ships,
            )
        floating = unchecked(
            f"{tag} is a floating tag: it names no version to compare",
            evidence.provider_name,
            evidence.source_url,
        )
        return replace(
            floating,
            no_longer_rebuilt=gone,
            note="\n".join(x for x in (floating.note, read_note) if x) or None,
        )
    parsed = image_tags.parse(tag)
    line_numbers = parsed.numbers if cmp.as_line and parsed.numbers else parsed.line
    line = ".".join(str(n) for n in line_numbers)
    kind = f"-{parsed.distro} tag" if parsed.distro else "tag"
    where = evidence.provider_name

    def pushed(t: ImageTag | None) -> str | None:
        if t is None:
            return None
        return (
            f"{t.name} was pushed to {where} on {t.pushed_on.isoformat()}"
            if t.pushed_on
            else f"{t.name} is on {where}; No push date known (the registry gives no dates)"
        )

    lines = [
        pushed(cmp.update_to)
        if cmp.update_to
        else f"No newer {kind} in the {line} line on {where}",
        read_note,
        pushed(cmp.newer_line),
    ]
    return ImageCurrency(
        band=CurrencyBand.AMBER if cmp.update_to or ships else CurrencyBand.GREEN,
        provider=evidence.provider_name,
        tags_url=evidence.source_url,
        update_to=cmp.update_to,
        newer_line=cmp.newer_line,
        rebuilt=image_tags.rebuilt(recorded_digest, cmp.installed),
        no_longer_rebuilt=gone,
        note="\n".join(x for x in lines if x),
        ships=ships,
        line_version=lv if cmp.as_line else None,
    )


# --- D-80: same release line and newer release line ---


class UpdateLines(NamedTuple):
    """D-80: a newer release in the installed line (`same_line`), and a newer line than the
    installed one (`newer_line`). Both can hold; an update counts once either way."""

    same_line: bool = False
    newer_line: bool = False


NO_UPDATE_LINES = UpdateLines()


def release_lines(
    recorded: str | None, line: str | None, targets: Iterable[str | None]
) -> UpdateLines:
    """Which lines the newer releases `targets` (the arrow, the newest in the line, the
    parentheses) are in, against the installed line: the line D-39 decides with
    (`line`, the lifecycle line else major.minor)."""
    current = versions.parse(recorded)
    if current is None:
        return NO_UPDATE_LINES
    prefix = versions.line_prefix(line) or current.numbers[:2]
    same = newer = False
    for t in targets:
        v = versions.parse(t)
        if v is None or v.key <= current.key:
            continue
        if versions.in_line(v, prefix):
            same = True
        else:
            newer = True
    return UpdateLines(same, newer)


def update_lines(i: EvaluatedInstallation) -> UpdateLines:
    """D-80 for an installation row: none for Gray currency or a content whose newer
    version comes with its image (D-72, M55). A base image row (the Software page) carries
    its image's facts, set from the image row (`images.as_installation`)."""
    if i.kind == "base_image":
        return UpdateLines(i.same_line_update, i.newer_line_update)
    if i.currency_band == CurrencyBand.GRAY or i.image_update is not None:
        return NO_UPDATE_LINES
    return release_lines(
        i.recorded_version, i.release_line, (i.update_to, i.latest_in_line, i.newer_line_release)
    )


def classified(i: EvaluatedInstallation) -> EvaluatedInstallation:
    """The row with its D-80 facts set from its current currency fields."""
    lines = update_lines(i)
    if (i.same_line_update, i.newer_line_update) == lines:
        return i
    return i.model_copy(
        update={"same_line_update": lines.same_line, "newer_line_update": lines.newer_line}
    )


def tag_lines(
    installed: str,
    update_to: str | None,
    newer_line: str | None,
    *,
    line_version: str | None = None,
    ships: str | None = None,
) -> UpdateLines:
    """D-80 for an image tag or build (D-72, M55): the arrow is in the installed line
    unless its version leaves it; the parentheses are always a newer line. D-84: what a
    re-pull of the same tag ships (`ships`) is in its line; `line_version`, the content
    version a less precise tag stands for."""
    same = ships is not None
    newer = False
    if update_to:
        if image_tags.same_line(installed, update_to, line_version):
            same = True
        else:
            newer = True
    return UpdateLines(same, newer or newer_line is not None)


def counts_as_update(i: EvaluatedInstallation) -> bool:
    """D-80: a newer release in the installed line or a newer line that counts on its own:
    a content's newer version comes with its image and counts through the image (D-72)."""
    return i.same_line_update or i.newer_line_update


def has_update(i: EvaluatedInstallation) -> bool:
    """Updates available: a counted update, or (D-72) a base image row whose tags were not
    checked while a content has a newer version."""
    return counts_as_update(i) or i.update_unconfirmed
