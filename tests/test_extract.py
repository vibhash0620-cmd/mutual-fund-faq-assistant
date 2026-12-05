"""Fact extractor tests. HTML comes from the saved snippet or an in-memory document."""

from datetime import date, datetime, timezone
from pathlib import Path

import pytest

from src.ingest.extract import FactSource, extract_facts, extract_scheme_facts
from src.ingest.parse import KeyValue, ParsedDocument, parse_document
from src.models import FactField

FIXTURE = Path(__file__).parent / "fixtures" / "midcap_snippet.html"
FETCHED_AT = datetime(2026, 12, 4, 20, 0, tzinfo=timezone.utc)
GROWW = "https://groww.in/mutual-funds/hdfc-mid-cap-fund-direct-growth"
AMC = "https://www.hdfcfund.com/explore/mutual-funds/hdfc-mid-cap-fund/direct"
SCHEME = "hdfc-mid-cap-direct-growth"


def _document(
    pairs: list[tuple[str, str]] | None = None,
    prose: str = "",
    *,
    scheme_id: str | None = SCHEME,
    source_url: str = GROWW,
    source_date: date = date(2026, 11, 30),
) -> ParsedDocument:
    return ParsedDocument(
        scheme_id=scheme_id,
        source_url=source_url,
        source_date=source_date,
        headings=[],
        pairs=[KeyValue(label=label, value=value) for label, value in (pairs or [])],
        prose=prose,
        pages=[],
    )


def _by_field(rows):
    return {row.field: row for row in rows}


def test_fixture_extracts_labeled_expense_ratio_and_skips_missing_benchmark() -> None:
    document = parse_document(
        FIXTURE.read_bytes(),
        scheme_id=SCHEME,
        source_url=GROWW,
        fetched_at=FETCHED_AT,
    )
    rows = _by_field(extract_facts(document, fetched_at=FETCHED_AT))

    assert set(rows) == {FactField.expense_ratio, FactField.exit_load, FactField.min_sip}
    assert rows[FactField.expense_ratio].value_text == "0.76%"
    assert rows[FactField.expense_ratio].value_num == 0.76
    assert rows[FactField.expense_ratio].unit == "%"
    assert rows[FactField.expense_ratio].confidence == 1.0
    assert rows[FactField.exit_load].value_text == "1% if redeemed within 1 year"
    assert rows[FactField.exit_load].value_num is None
    assert rows[FactField.min_sip].value_text == "Rs 100"
    assert rows[FactField.min_sip].value_num == 100
    assert rows[FactField.min_sip].unit == "INR"
    assert str(rows[FactField.expense_ratio].source_url) == GROWW
    assert rows[FactField.expense_ratio].source_date == date(2026, 11, 30)
    assert rows[FactField.expense_ratio].fetched_at == FETCHED_AT
    assert rows[FactField.expense_ratio].scheme_id == SCHEME


def test_sibling_labels_from_a_scheme_page() -> None:
    raw = """
    <html><body>
      <div><div>Expense ratio</div><div>0.73%</div></div>
      <div><h4>Exit load</h4><div>Exit load of 1% if redeemed within 1 year.</div></div>
      <div><span>Min. for SIP</span><span>₹100</span></div>
      <div><h5>Exit load</h5><p>A fee payable to a mutual fund house for exiting a fund.</p></div>
      <div><span>Fund benchmark</span><span>NIFTY Midcap 150 Total Return Index</span></div>
    </body></html>
    """.encode()
    document = parse_document(raw, scheme_id=SCHEME, source_url=GROWW, fetched_at=FETCHED_AT)
    rows = _by_field(extract_facts(document, fetched_at=FETCHED_AT))

    assert rows[FactField.expense_ratio].value_text == "0.73%"
    assert rows[FactField.exit_load].value_text == "Exit load of 1% if redeemed within 1 year."
    assert rows[FactField.min_sip].value_text == "₹100"
    assert rows[FactField.min_sip].value_num == 100
    assert rows[FactField.benchmark].value_text == "NIFTY Midcap 150 Total Return Index"
    assert "a fee payable" not in rows[FactField.exit_load].value_text.lower()


def test_labeled_rows_for_lock_in_riskometer_and_benchmark() -> None:
    document = _document(
        [
            ("Lock-in period", "3 years"),
            ("Riskometer", "Very High"),
            ("Benchmark", "NIFTY Midcap 150"),
            ("Exit load", "Nil"),
        ]
    )
    rows = _by_field(extract_facts(document, fetched_at=FETCHED_AT))

    assert rows[FactField.elss_lockin].value_text == "3 years"
    assert rows[FactField.elss_lockin].value_num == 3
    assert rows[FactField.elss_lockin].unit == "years"
    assert rows[FactField.riskometer].value_text == "Very High"
    assert rows[FactField.riskometer].value_num is None
    assert rows[FactField.benchmark].value_text == "NIFTY Midcap 150"
    assert rows[FactField.benchmark].value_num is None
    assert rows[FactField.exit_load].value_text == "Nil"
    assert rows[FactField.exit_load].value_num is None


def test_missing_value_and_unlabeled_prose_produce_no_row() -> None:
    document = _document(
        [("Benchmark", "N/A"), ("Fund manager", "A Person"), ("1 year return", "12%")],
        prose=(
            "The expense ratio is 0.55% and the benchmark is NIFTY 50.\n"
            "Benchmark beating the category is not a fact.\n"
            "please note this direct plan expense ratio 0.10%"
        ),
    )

    assert extract_facts(document, fetched_at=FETCHED_AT) == []


def test_table_wins_over_a_different_labeled_line() -> None:
    document = _document(
        [("Direct plan expense ratio", "0.76%")],
        prose="Expense ratio: 9.99%",
    )
    rows = extract_facts(document, fetched_at=FETCHED_AT)

    assert len(rows) == 1
    assert rows[0].value_text == "0.76%"
    assert rows[0].confidence == 0.9


def test_exact_label_replaces_a_weaker_row() -> None:
    document = _document(
        [
            ("Direct plan expense ratio", "0.50%"),
            ("Expense ratio", "0.76%"),
        ]
    )
    rows = extract_facts(document, fetched_at=FETCHED_AT)

    assert len(rows) == 1
    assert rows[0].value_text == "0.76%"
    assert rows[0].confidence == 1.0


def test_partial_label_is_dropped_below_the_threshold() -> None:
    document = _document([("Direct plan expense ratio", "0.76%")])

    assert extract_facts(document, fetched_at=FETCHED_AT, threshold=0.95) == []
    kept = extract_facts(document, fetched_at=FETCHED_AT)
    assert len(kept) == 1
    assert kept[0].confidence == 0.9


def test_spaced_fact_line_is_kept_and_a_sentence_is_not() -> None:
    document = _document(
        prose="Expense ratio 0.66%\nThis scheme invests in large caps.\nBenchmark NIFTY 100 TRI"
    )
    rows = _by_field(extract_facts(document, fetched_at=FETCHED_AT))

    assert rows[FactField.expense_ratio].value_text == "0.66%"
    assert rows[FactField.expense_ratio].confidence == 0.85
    assert rows[FactField.benchmark].value_text == "NIFTY 100 TRI"
    assert "large caps" not in rows[FactField.benchmark].value_text


def test_groww_and_amc_rows_are_both_kept_with_official_first() -> None:
    groww = _document([("Expense ratio", "0.80%")], source_url=GROWW)
    amc = _document([("Expense ratio", "0.76%")], source_url=AMC)
    rows = extract_scheme_facts(
        [
            FactSource(document=groww, fetched_at=FETCHED_AT),
            FactSource(document=amc, fetched_at=FETCHED_AT),
        ]
    )

    assert len(rows) == 2
    assert rows[0].value_text == "0.76%"
    assert str(rows[0].source_url) == AMC
    assert rows[1].value_text == "0.80%"
    assert str(rows[1].source_url) == GROWW
    assert rows[0].field == rows[1].field == FactField.expense_ratio


def test_same_source_url_is_updated_without_a_duplicate() -> None:
    first = _document([("Expense ratio", "0.70%")], source_url=GROWW)
    second = _document([("Expense ratio", "0.76%")], source_url=GROWW)
    amc = _document([("Expense ratio", "0.76%")], source_url=AMC)
    rows = extract_scheme_facts(
        [
            FactSource(document=first, fetched_at=FETCHED_AT),
            FactSource(document=amc, fetched_at=FETCHED_AT),
            FactSource(document=second, fetched_at=FETCHED_AT),
        ]
    )

    assert [(row.value_text, str(row.source_url)) for row in rows] == [
        ("0.76%", AMC),
        ("0.76%", GROWW),
    ]


def test_process_page_and_naive_timestamp_are_rejected() -> None:
    process = _document([("Expense ratio", "0.76%")], scheme_id=None, source_url=AMC)
    assert extract_facts(process, fetched_at=FETCHED_AT) == []

    with pytest.raises(ValueError, match="timezone-aware"):
        extract_facts(_document([("Expense ratio", "0.76%")]), fetched_at=datetime(2026, 12, 4))
