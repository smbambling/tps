"""Rancher Government product lifecycle tables (HTML) → lifecycle dates per version line.

Each table follows a heading naming the product line ("Rancher", "RKE2/k3s", …); the
source key is that heading as a slug (`rancher`, `rke2-k3s`). Columns: Version, GA,
EOM, EOL (some rows leave EOM empty).
"""

import re
from datetime import date, datetime
from html.parser import HTMLParser

from tps.providers.base import Http, ProviderError
from tps.schemas.common import EvidenceProvider, label
from tps.schemas.evidence import LifecycleEvidence

URL = "https://ranchergovernment.com/product-lifecycle-dates"

_MONTHS = {
    m: i
    for i, names in enumerate(
        [
            ("jan", "january"),
            ("feb", "february"),
            ("mar", "march"),
            ("apr", "april"),
            ("may",),
            ("jun", "june"),
            ("jul", "july"),
            ("aug", "august"),
            ("sep", "sept", "september"),
            ("oct", "october"),
            ("nov", "november"),
            ("dec", "december"),
        ],
        start=1,
    )
    for m in names
}
_DATE = re.compile(r"^(\d{1,2})\s+([A-Za-z]+)\.?\s+(\d{4})$")
_LINE = re.compile(r"^v?(\d+(?:\.\d+)*)(?:\.x)?\b")


def slug(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", text.casefold()).strip("-")


def parse_rgs_date(text: str) -> date | None:
    m = _DATE.match(text.strip())
    if not m or m[2].casefold() not in _MONTHS:
        return None
    try:
        return date(int(m[3]), _MONTHS[m[2].casefold()], int(m[1]))
    except ValueError:
        return None


def version_line(text: str) -> str | None:
    m = _LINE.match(text.strip())
    return m[1] if m else None


class _Tables(HTMLParser):
    """Collect (heading, rows) for every table; rows are lists of cell texts."""

    def __init__(self) -> None:
        super().__init__()
        self.tables: list[tuple[str, list[list[str]]]] = []
        self._heading = ""
        self._in_heading = False
        self._buf: list[str] = []
        self._rows: list[list[str]] | None = None
        self._row: list[str] | None = None
        self._cell: list[str] | None = None

    def handle_starttag(self, tag: str, attrs: object) -> None:
        if tag in {"h1", "h2", "h3", "h4"}:
            self._in_heading, self._buf = True, []
        elif tag == "table":
            self._rows = []
        elif tag == "tr" and self._rows is not None:
            self._row = []
        elif tag in {"td", "th"} and self._row is not None:
            self._cell = []

    def handle_endtag(self, tag: str) -> None:
        if tag in {"h1", "h2", "h3", "h4"} and self._in_heading:
            self._in_heading = False
            self._heading = " ".join("".join(self._buf).split())
        elif tag in {"td", "th"} and self._cell is not None and self._row is not None:
            self._row.append(" ".join("".join(self._cell).split()))
            self._cell = None
        elif tag == "tr" and self._row is not None and self._rows is not None:
            self._rows.append(self._row)
            self._row = None
        elif tag == "table" and self._rows is not None:
            self.tables.append((self._heading, self._rows))
            self._rows = None

    def handle_data(self, data: str) -> None:
        if self._in_heading:
            self._buf.append(data)
        if self._cell is not None:
            self._cell.append(data)


def parse_tables(html: str) -> dict[str, list[list[str]]]:
    p = _Tables()
    p.feed(html)
    out: dict[str, list[list[str]]] = {}
    for heading, rows in p.tables:
        if rows and [c.casefold() for c in rows[0][:2]] == ["version", "ga"]:
            out.setdefault(slug(heading), rows)
    return out


def _cell(row: list[str], i: int | None) -> date | None:
    return parse_rgs_date(row[i]) if i is not None and i < len(row) else None


async def lifecycle(
    http: Http, product_id: str, key: str, now: datetime
) -> list[LifecycleEvidence]:
    tables = parse_tables(await http.text(URL))
    rows = tables.get(key)
    if rows is None:
        known = ", ".join(sorted(tables)) or "none"
        raise ProviderError(f"Rancher Government has no table {key!r} (tables: {known})")
    header = [c.casefold() for c in rows[0]]
    col = {name: header.index(name) for name in ("ga", "eom", "eol") if name in header}
    out = []
    for row in rows[1:]:
        line = version_line(row[0]) if row else None
        if line is None:
            continue
        out.append(
            LifecycleEvidence(
                product_id=product_id,
                version_line=line,
                released_on=_cell(row, col.get("ga")),
                maintenance_from=_cell(row, col.get("eom")),
                support_end_date=_cell(row, col.get("eol")),
                provider_name=label(EvidenceProvider.RGS),
                source_url=URL,
                retrieved_at=now,
            )
        )
    if not out:
        raise ProviderError(f"Rancher Government table {key!r} has no usable rows")
    return out
