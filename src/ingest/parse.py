"""Parse one fetched HTML page or PDF into scheme-scoped text.

Chrome is removed from HTML: nav, ads, scripts, styles, and comments.
Headings and key-value tables are kept. PDF text is extracted per page.
The document is tagged with scheme_id (null for a process page), source_url,
and source_date. source_date is the parsed "as of" or "last updated" date
when the page states one; otherwise it is the UTC date of the fetch.
"""

import re
from datetime import date, datetime, timezone
from io import BytesIO

from bs4 import BeautifulSoup, Comment, NavigableString, Tag
from pydantic import BaseModel, ConfigDict, Field, field_validator
from pypdf import PdfReader

from src.ingest.fetch import FetchRecord

_CHROME_CLASS = re.compile(
    r"(?:^|_)(?:footer|navbar|navitem|navcontainer|site-header|site-footer)",
    re.IGNORECASE,
)
_AD_EDGE = re.compile(
    r"(?:^|[\s_\-])(?:ads?|adverts?|advertisements?|sponsored|promos?)(?:$|[\s_\-])",
    re.IGNORECASE,
)
_DATE_PREFIX = r"(?:as\s+of|as\s+on|as\s+at|last\s+updated(?:\s+on)?|updated\s+on)\s*[:\-]?\s*"
_DAY_MONTH_YEAR = re.compile(
    _DATE_PREFIX + r"(\d{1,2})(?:st|nd|rd|th)?\s+([A-Za-z]+),?\s+(\d{4})",
    re.IGNORECASE,
)
_MONTH_DAY_YEAR = re.compile(
    _DATE_PREFIX + r"([A-Za-z]+)\s+(\d{1,2})(?:st|nd|rd|th)?,?\s+(\d{4})",
    re.IGNORECASE,
)
_ISO_DATE = re.compile(_DATE_PREFIX + r"(\d{4})-(\d{2})-(\d{2})", re.IGNORECASE)
_NUMERIC_DATE = re.compile(
    _DATE_PREFIX + r"(\d{1,2})[./-](\d{1,2})[./-](\d{4})",
    re.IGNORECASE,
)
_MONTHS = {
    "jan": 1,
    "january": 1,
    "feb": 2,
    "february": 2,
    "mar": 3,
    "march": 3,
    "apr": 4,
    "april": 4,
    "may": 5,
    "jun": 6,
    "june": 6,
    "jul": 7,
    "july": 7,
    "aug": 8,
    "august": 8,
    "sep": 9,
    "sept": 9,
    "september": 9,
    "oct": 10,
    "october": 10,
    "nov": 11,
    "november": 11,
    "dec": 12,
    "december": 12,
}


class ParseError(ValueError):
    """Raised when a fetched body cannot be parsed."""


class KeyValue(BaseModel):
    """One labeled row from a table or definition list."""

    model_config = ConfigDict(extra="forbid")

    label: str = Field(min_length=1)
    value: str = Field(min_length=1)


class ParsedPage(BaseModel):
    """Text extracted from a single PDF page."""

    model_config = ConfigDict(extra="forbid")

    number: int = Field(ge=1)
    text: str


class ParsedDocument(BaseModel):
    """One corpus document. scheme_id is null for a process page."""

    model_config = ConfigDict(extra="forbid")

    scheme_id: str | None = None
    source_url: str = Field(min_length=1)
    source_date: date
    headings: list[str]
    pairs: list[KeyValue]
    prose: str
    pages: list[ParsedPage]

    @field_validator("scheme_id")
    @classmethod
    def scheme_id_is_one_segment(cls, value: str | None) -> str | None:
        if value is None:
            return None
        if not value.strip() or value in {".", ".."} or "/" in value or "\\" in value:
            raise ValueError("scheme_id must be a single path segment")
        return value


def parse_document(
    raw: bytes,
    *,
    scheme_id: str | None,
    source_url: str,
    fetched_at: datetime,
    content_type: str | None = None,
    filename: str | None = None,
) -> ParsedDocument:
    """Parse one HTML page or one PDF. Does not combine documents."""

    if not raw:
        raise ParseError("empty document")
    if not str(source_url or "").strip():
        raise ParseError("missing source_url")
    moment = _as_utc(fetched_at)
    if _is_pdf(raw, content_type, filename):
        return _parse_pdf(raw, scheme_id=scheme_id, source_url=source_url, fetched_at=moment)
    return _parse_html(raw, scheme_id=scheme_id, source_url=source_url, fetched_at=moment)


def parse_fetched(record: FetchRecord, raw: bytes) -> ParsedDocument:
    """Parse a successful fetch. Failed fetches are refused."""

    if not record.ok:
        raise ParseError("refusing to parse a failed fetch")
    return parse_document(
        raw,
        scheme_id=record.scheme_id,
        source_url=record.final_url or record.requested_url,
        fetched_at=record.fetched_at,
        filename=record.path,
    )


def _parse_html(
    raw: bytes,
    *,
    scheme_id: str | None,
    source_url: str,
    fetched_at: datetime,
) -> ParsedDocument:
    soup = BeautifulSoup(raw, "html.parser")
    _drop_chrome(soup)
    visible = _text_lines(soup)
    headings = [_clean(tag.get_text(" ")) for tag in soup.find_all(["h1", "h2", "h3", "h4", "h5", "h6"])]
    headings = [heading for heading in headings if heading]
    pairs = _take_pairs(soup)
    prose = "\n".join(_text_lines(soup))
    return ParsedDocument(
        scheme_id=scheme_id,
        source_url=source_url,
        source_date=_source_date("\n".join(visible), fetched_at),
        headings=headings,
        pairs=pairs,
        prose=prose,
        pages=[],
    )


def _parse_pdf(
    raw: bytes,
    *,
    scheme_id: str | None,
    source_url: str,
    fetched_at: datetime,
) -> ParsedDocument:
    try:
        reader = PdfReader(BytesIO(raw))
        if reader.is_encrypted and reader.decrypt("") == 0:
            raise ParseError("encrypted PDF")
        pages = [
            ParsedPage(number=index, text=_clean_block(page.extract_text() or ""))
            for index, page in enumerate(reader.pages, start=1)
        ]
    except ParseError:
        raise
    except Exception as exc:
        raise ParseError("could not read PDF") from exc
    prose = "\n\n".join(page.text for page in pages if page.text)
    return ParsedDocument(
        scheme_id=scheme_id,
        source_url=source_url,
        source_date=_source_date(prose, fetched_at),
        headings=[],
        pairs=[],
        prose=prose,
        pages=pages,
    )


def _drop_chrome(soup: BeautifulSoup) -> None:
    if soup.head is not None:
        soup.head.decompose()
    for tag in soup.find_all(["script", "style", "noscript", "template", "iframe", "svg", "canvas"]):
        tag.decompose()
    for comment in soup.find_all(string=lambda value: isinstance(value, Comment)):
        comment.extract()
    for tag in list(soup.find_all(["nav", "header", "footer"])):
        _drop(tag)
    for tag in list(soup.find_all(True)):
        if not _attached(tag):
            continue
        role = tag.get("role")
        if isinstance(role, str) and role.lower() in {"navigation", "banner", "contentinfo"}:
            _drop(tag)
            continue
        if _is_ad(tag) or _is_site_chrome(tag):
            _drop(tag)


def _attached(tag: Tag) -> bool:
    return tag.parent is not None and tag.attrs is not None


def _drop(tag: Tag) -> None:
    if _attached(tag):
        tag.decompose()


def _is_ad(tag: Tag) -> bool:
    if tag.name in {"html", "body", "main", "article"}:
        return False
    tokens: list[str] = []
    classes = tag.get("class") or []
    if isinstance(classes, str):
        classes = classes.split()
    tokens.extend(str(item) for item in classes)
    ident = tag.get("id")
    if isinstance(ident, str):
        tokens.append(ident)
    return any(_AD_EDGE.search(token) for token in tokens)


def _is_site_chrome(tag: Tag) -> bool:
    if tag.name in {"html", "body", "main", "article"}:
        return False
    tokens: list[str] = []
    classes = tag.get("class") or []
    if isinstance(classes, str):
        classes = classes.split()
    tokens.extend(str(item) for item in classes)
    ident = tag.get("id")
    if isinstance(ident, str):
        tokens.append(ident)
    return any(_CHROME_CLASS.search(token) for token in tokens)


def _take_pairs(soup: BeautifulSoup) -> list[KeyValue]:
    groups: list[list[KeyValue]] = []
    for table in reversed(soup.find_all("table")):
        found = _pairs_from_table(table)
        if found:
            groups.append(found)
            _drop(table)
    pairs: list[KeyValue] = []
    for group in reversed(groups):
        pairs.extend(group)
    for dl in list(soup.find_all("dl")):
        pairs.extend(_pairs_from_dl(dl))
        _drop(dl)
    pairs.extend(_sibling_pairs(soup))
    return pairs


def _pairs_from_table(table: Tag) -> list[KeyValue]:
    if table.find("table"):
        return []
    rows: list[list[Tag]] = []
    for tr in table.find_all("tr"):
        cells = tr.find_all(["th", "td"], recursive=False)
        if cells:
            rows.append(cells)
    if not rows:
        return []
    # One header row and one value row: labels run across.
    if (
        len(rows) == 2
        and len(rows[0]) == len(rows[1])
        and len(rows[0]) >= 2
        and all(cell.name == "th" for cell in rows[0])
        and all(cell.name == "td" for cell in rows[1])
    ):
        return _zip_pairs(rows[0], rows[1])
    # Each row is a label and its value.
    if all(len(row) == 2 for row in rows):
        pairs: list[KeyValue] = []
        for row in rows:
            pairs.extend(_zip_pairs([row[0]], [row[1]]))
        return pairs
    return []


def _zip_pairs(labels: list[Tag], values: list[Tag]) -> list[KeyValue]:
    pairs: list[KeyValue] = []
    for label_cell, value_cell in zip(labels, values):
        label = _clean(label_cell.get_text(" "))
        value = _clean(value_cell.get_text(" "))
        if label and value:
            pairs.append(KeyValue(label=label, value=value))
    return pairs


def _pairs_from_dl(dl: Tag) -> list[KeyValue]:
    pairs: list[KeyValue] = []
    for term in dl.find_all("dt", recursive=False):
        value_tag = term.find_next_sibling("dd")
        if value_tag is None:
            continue
        label = _clean(term.get_text(" "))
        value = _clean(value_tag.get_text(" "))
        if label and value:
            pairs.append(KeyValue(label=label, value=value))
    return pairs


def _sibling_pairs(soup: BeautifulSoup) -> list[KeyValue]:
    """Label/value blocks that are two siblings rather than a table row."""

    found: list[KeyValue] = []
    for parent in reversed(list(soup.find_all(True))):
        if not _attached(parent) or parent.name in {"html", "body", "main", "article"}:
            continue
        children = [child for child in parent.find_all(recursive=False) if isinstance(child, Tag)]
        if len(children) != 2:
            continue
        label = _direct_label(children[0])
        value = _dedupe_repeated(_clean(children[1].get_text(" ")))
        if not _looks_like_pair(label, value):
            continue
        found.append(KeyValue(label=label, value=value))
        _drop(parent)
    found.reverse()
    return found


def _direct_label(tag: Tag) -> str:
    """Use the first text in the label, not a nested tooltip."""

    for child in tag.children:
        if isinstance(child, NavigableString):
            text = _clean(str(child))
            if text:
                return text
            continue
        if (
            isinstance(child, Tag)
            and child.name in {"span", "strong", "b", "em", "small"}
            and child.find(True) is None
        ):
            text = _clean(child.get_text(" "))
            if text:
                return text
        break
    if all(not isinstance(child, Tag) for child in tag.children):
        return _clean(tag.get_text(" "))
    return ""


def _looks_like_pair(label: str, value: str) -> bool:
    if not label or not value or label.casefold() == value.casefold():
        return False
    if len(label) > 60 or len(label.split()) > 8 or label[-1] in ".?!":
        return False
    words = value.split()
    if len(value) > 900 or len(words) > 120:
        return False
    if value.lower().startswith("a fee ") and not re.search(r"\d", value):
        return False
    if not re.search(r"\d", value) and len(words) > 6:
        return False
    return True


def _dedupe_repeated(value: str) -> str:
    words = value.split()
    if len(words) >= 2 and len(words) % 2 == 0:
        half = len(words) // 2
        if words[:half] == words[half:]:
            return " ".join(words[:half])
    return value


def _text_lines(soup: BeautifulSoup) -> list[str]:
    lines: list[str] = []
    for line in soup.get_text("\n").splitlines():
        cleaned = _clean(line)
        if cleaned:
            lines.append(cleaned)
    return lines


def _clean_block(text: str) -> str:
    lines = [_clean(line) for line in text.splitlines()]
    return "\n".join(line for line in lines if line)


def _clean(text: str) -> str:
    return re.sub(r"\s+", " ", text.replace("\xa0", " ")).strip()


def _source_date(text: str, fetched_at: datetime) -> date:
    found = _find_source_date(text)
    if found is not None:
        return found
    return fetched_at.astimezone(timezone.utc).date()


def _find_source_date(text: str) -> date | None:
    match = _ISO_DATE.search(text)
    if match:
        parsed = _make_date(int(match.group(1)), int(match.group(2)), int(match.group(3)))
        if parsed is not None:
            return parsed
    match = _DAY_MONTH_YEAR.search(text)
    if match:
        parsed = _make_date(int(match.group(3)), _month_number(match.group(2)), int(match.group(1)))
        if parsed is not None:
            return parsed
    match = _MONTH_DAY_YEAR.search(text)
    if match:
        parsed = _make_date(int(match.group(3)), _month_number(match.group(1)), int(match.group(2)))
        if parsed is not None:
            return parsed
    match = _NUMERIC_DATE.search(text)
    if match:
        parsed = _make_date(int(match.group(3)), int(match.group(2)), int(match.group(1)))
        if parsed is not None:
            return parsed
    return None


def _month_number(name: str) -> int | None:
    return _MONTHS.get(name.lower())


def _make_date(year: int, month: int | None, day: int) -> date | None:
    if month is None:
        return None
    try:
        return date(year, month, day)
    except ValueError:
        return None


def _as_utc(value: datetime) -> datetime:
    if value.tzinfo is None:
        raise ValueError("fetched_at must be timezone-aware")
    return value.astimezone(timezone.utc)


def _is_pdf(raw: bytes, content_type: str | None, filename: str | None) -> bool:
    if raw.lstrip().startswith(b"%PDF"):
        return True
    if "pdf" in (content_type or "").lower():
        return True
    name = (filename or "").lower().split("?", 1)[0]
    return name.endswith(".pdf")
