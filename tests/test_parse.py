"""Parser tests. The HTML fixture is a saved snippet, not a live fetch."""

from datetime import date, datetime, timezone
from pathlib import Path

import pytest

from src.ingest.fetch import FetchRecord, FetchRole
from src.ingest.parse import ParseError, parse_document, parse_fetched

FIXTURE = Path(__file__).parent / "fixtures" / "midcap_snippet.html"
FETCHED_AT = datetime(2026, 12, 4, 20, 0, tzinfo=timezone.utc)
SOURCE = "https://groww.in/mutual-funds/hdfc-mid-cap-fund-direct-growth"


def _html(body: str) -> bytes:
    return f"<html><body>{body}</body></html>".encode()


def _parse(raw: bytes, **kwargs):
    return parse_document(
        raw,
        scheme_id=kwargs.get("scheme_id", "hdfc-mid-cap-direct-growth"),
        source_url=kwargs.get("source_url", SOURCE),
        fetched_at=kwargs.get("fetched_at", FETCHED_AT),
        content_type=kwargs.get("content_type"),
        filename=kwargs.get("filename"),
    )


def _kept_text(document) -> str:
    parts = [
        *document.headings,
        *[f"{pair.label} {pair.value}" for pair in document.pairs],
        document.prose,
        *[page.text for page in document.pages],
    ]
    return "\n".join(parts)


def _pdf_bytes(pages: list[str]) -> bytes:
    """Minimal Helvetica PDF. One string block per page."""

    streams: list[bytes] = []
    for text in pages:
        lines = text.split("\n")
        ops = ["BT", "/F1 12 Tf", "50 750 Td"]
        for index, line in enumerate(lines):
            if index:
                ops.append("0 -16 Td")
            escaped = line.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")
            ops.append(f"({escaped}) Tj")
        ops.append("ET")
        streams.append("\n".join(ops).encode("ascii"))

    page_ids = [4 + (index * 2) for index in range(len(streams))]
    content_ids = [page_id + 1 for page_id in page_ids]
    objects: list[bytes] = [b""]
    kids = " ".join(f"{page_id} 0 R" for page_id in page_ids)
    objects.append(b"<< /Type /Catalog /Pages 2 0 R >>")
    objects.append(f"<< /Type /Pages /Count {len(streams)} /Kids [{kids}] >>".encode("ascii"))
    objects.append(b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>")
    for page_id, content_id, stream in zip(page_ids, content_ids, streams):
        while len(objects) <= content_id:
            objects.append(b"")
        objects[page_id] = (
            f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] "
            f"/Contents {content_id} 0 R /Resources << /Font << /F1 3 0 R >> >> >>"
        ).encode("ascii")
        objects[content_id] = (
            b"<< /Length " + str(len(stream)).encode("ascii") + b" >>\nstream\n" + stream + b"\nendstream"
        )

    out = bytearray(b"%PDF-1.4\n")
    offsets = [0]
    for index in range(1, len(objects)):
        offsets.append(len(out))
        out += f"{index} 0 obj\n".encode("ascii")
        out += objects[index]
        out += b"\nendobj\n"
    xref_at = len(out)
    total = len(objects)
    out += f"xref\n0 {total}\n".encode("ascii")
    out += b"0000000000 65535 f \n"
    for offset in offsets[1:]:
        out += f"{offset:010d} 00000 n \n".encode("ascii")
    out += (
        f"trailer << /Size {total} /Root 1 0 R >>\nstartxref\n{xref_at}\n%%EOF\n".encode("ascii")
    )
    return bytes(out)


def test_fixture_extracts_expense_ratio_and_ignores_missing_benchmark() -> None:
    document = _parse(FIXTURE.read_bytes())
    by_label = {pair.label.lower(): pair.value for pair in document.pairs}

    assert by_label["expense ratio"] == "0.76%"
    assert by_label["exit load"] == "1% if redeemed within 1 year"
    assert by_label["minimum sip"] == "Rs 100"
    assert not any("benchmark" in pair.label.lower() for pair in document.pairs)

    kept = _kept_text(document).lower()
    assert "benchmark" not in kept
    assert "nifty" not in kept
    assert "9.99%" not in kept
    assert "guaranteed" not in kept
    assert "home mutual funds" not in kept
    assert "mid-cap stocks" in kept
    assert document.headings == ["HDFC Mid Cap Fund – Direct Growth"]
    assert document.scheme_id == "hdfc-mid-cap-direct-growth"
    assert document.source_url == SOURCE
    assert document.source_date == date(2026, 11, 30)
    assert document.pages == []


def test_nested_chrome_does_not_break_parsing() -> None:
    raw = _html(
        '<div class="footerLinks"><div class="footerNested">Home Mutual Funds</div></div>'
        "<table><tr><th>Expense ratio</th><td>0.73%</td></tr></table>"
    )
    document = _parse(raw)
    assert document.pairs[0].value == "0.73%"
    assert "Home Mutual Funds" not in document.prose


def test_process_page_keeps_null_scheme_id() -> None:
    raw = _html(
        "<nav>Login</nav>"
        "<h1>Download account statement</h1>"
        "<ol><li>Open Statements.</li><li>Download the capital gains report.</li></ol>"
        "<p>Last updated: 4 December 2026</p>"
    )
    document = _parse(raw, scheme_id=None, source_url="https://www.hdfcfund.com/services/consolidated-account-statement")

    assert document.scheme_id is None
    assert document.source_date == date(2026, 12, 4)
    assert "Open Statements." in document.prose
    assert "capital gains report" in document.prose
    assert "Login" not in document.prose
    assert document.pairs == []


def test_fetch_date_is_used_when_the_page_has_no_as_of_date() -> None:
    document = _parse(_html("<h1>HDFC Large Cap Fund</h1><p>Expense ratio is published in the table.</p>"))

    assert document.source_date == date(2026, 12, 4)


@pytest.mark.parametrize(
    ("sentence", "expected"),
    [
        ("Facts as of 30 November 2026.", date(2026, 11, 30)),
        ("Last updated: 15 January 2026", date(2026, 1, 15)),
        ("as on 4th December 2026", date(2026, 12, 4)),
        ("Updated on March 2, 2026", date(2026, 3, 2)),
        ("as of 2026-03-02", date(2026, 3, 2)),
        ("as of 02-03-2026", date(2026, 3, 2)),
    ],
)
def test_source_date_phrases(sentence: str, expected: date) -> None:
    document = _parse(_html(f"<p>{sentence}</p>"))
    assert document.source_date == expected


def test_horizontal_table_and_definition_list_are_pairs() -> None:
    raw = _html(
        "<table>"
        "<tr><th>Expense ratio</th><th>Exit load</th></tr>"
        "<tr><td>0.81%</td><td>Nil</td></tr>"
        "</table>"
        "<dl><dt>Minimum SIP</dt><dd>Rs 100</dd></dl>"
    )
    document = _parse(raw)
    by_label = {pair.label.lower(): pair.value for pair in document.pairs}

    assert by_label == {
        "expense ratio": "0.81%",
        "exit load": "Nil",
        "minimum sip": "Rs 100",
    }
    assert "0.81%" not in document.prose


def test_documents_are_parsed_separately() -> None:
    mid = _parse(
        _html("<table><tr><th>Expense ratio</th><td>0.76%</td></tr></table>"),
        scheme_id="hdfc-mid-cap-direct-growth",
    )
    small = _parse(
        _html("<table><tr><th>Expense ratio</th><td>0.69%</td></tr></table>"),
        scheme_id="hdfc-small-cap-direct-growth",
    )

    assert mid.scheme_id != small.scheme_id
    assert mid.pairs[0].value == "0.76%"
    assert small.pairs[0].value == "0.69%"
    assert "0.69%" not in _kept_text(mid)
    assert "0.76%" not in _kept_text(small)


def test_pdf_text_is_extracted_per_page() -> None:
    raw = _pdf_bytes(
        [
            "ALPHAONLY expense ratio 0.76%\nAs of 15 Jan 2026",
            "BETAONLY capital gains statement steps",
        ]
    )
    document = _parse(
        raw,
        scheme_id=None,
        source_url="https://www.hdfcfund.com/factsheet.pdf",
        content_type="application/pdf",
    )

    assert [page.number for page in document.pages] == [1, 2]
    assert "ALPHAONLY" in document.pages[0].text
    assert "BETAONLY" not in document.pages[0].text
    assert "BETAONLY" in document.pages[1].text
    assert "ALPHAONLY" not in document.pages[1].text
    assert document.source_date == date(2026, 1, 15)
    assert document.scheme_id is None
    assert document.pairs == []


def test_parse_fetched_uses_the_final_url_and_refuses_failures() -> None:
    record = FetchRecord(
        scheme_id="hdfc-mid-cap-direct-growth",
        role=FetchRole.groww,
        requested_url="https://groww.in/start",
        final_url=SOURCE,
        status_code=200,
        content_hash="abc",
        fetched_at=FETCHED_AT,
        path="hdfc-mid-cap-direct-growth/groww-20261204T200000000000Z.html",
        ok=True,
        error=None,
    )
    document = parse_fetched(record, FIXTURE.read_bytes())
    assert document.source_url == SOURCE
    assert document.pairs[0].label == "Expense ratio"

    failed = record.model_copy(update={"ok": False, "error": "HTTP 404", "status_code": 404, "final_url": None})
    with pytest.raises(ParseError, match="failed fetch"):
        parse_fetched(failed, FIXTURE.read_bytes())


def test_empty_body_and_naive_timestamp_are_rejected() -> None:
    with pytest.raises(ParseError, match="empty document"):
        _parse(b"")
    with pytest.raises(ValueError, match="timezone-aware"):
        _parse(b"<html><body><p>Expense ratio</p></body></html>", fetched_at=datetime(2026, 12, 4))


def test_unreadable_pdf_raises() -> None:
    with pytest.raises(ParseError, match="could not read PDF"):
        _parse(b"%PDF-1.4\nnot a pdf", content_type="application/pdf")
