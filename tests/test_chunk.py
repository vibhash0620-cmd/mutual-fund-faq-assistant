"""Chunker: scheme isolation, noise stripping, short process chunks."""

from datetime import date, datetime, timezone

import pytest

from src.ingest.chunk import (
    HARD_CEILING,
    OVERLAP_WORDS,
    clean_prose,
    chunk_document,
    chunk_documents,
    chunk_text,
)
from src.ingest.parse import ParsedDocument
from src.models import ChunkTopic

FETCHED_AT = datetime(2026, 12, 4, 20, 0, tzinfo=timezone.utc)
MID = "hdfc-mid-cap-direct-growth"
SMALL = "hdfc-small-cap-direct-growth"


def _document(
    scheme_id: str | None,
    prose: str,
    url: str,
    *,
    headings: list[str] | None = None,
) -> ParsedDocument:
    return ParsedDocument(
        scheme_id=scheme_id,
        source_url=url,
        source_date=date(2026, 11, 30),
        headings=headings or [],
        pairs=[],
        prose=prose,
        pages=[],
    )


def test_two_scheme_texts_never_share_a_chunk() -> None:
    mid_prose = (
        "About HDFC Mid Cap Fund. MIDONLY The mid cap scheme invests primarily "
        "in mid-sized companies with long-term capital appreciation as the goal. " * 40
    )
    small_prose = (
        "About HDFC Small Cap Fund. SMALLONLY The small cap scheme invests "
        "primarily in smaller companies for long-term growth potential. " * 40
    )
    documents = [
        _document(
            MID,
            mid_prose,
            "https://www.hdfcfund.com/explore/mutual-funds/hdfc-mid-cap-fund/direct",
            headings=["About HDFC Mid Cap Fund"],
        ),
        _document(
            SMALL,
            small_prose,
            "https://www.hdfcfund.com/explore/mutual-funds/hdfc-small-cap-fund/direct",
            headings=["About HDFC Small Cap Fund"],
        ),
        _document(
            None,
            (
                "FAQs 1. What is an Account Statement (AS)? An Account Statement "
                "is a consolidated document that provides a detailed summary of "
                "all mutual fund transactions carried out by an investor. "
                "2. How do I download a capital gains statement? Open the "
                "official portal, enter your folio, and request the report by email."
            ),
            "https://www.hdfcfund.com/services/consolidated-account-statement",
            headings=["FAQs"],
        ),
    ]

    chunks = chunk_documents(documents, fetched_at=FETCHED_AT)

    assert chunks
    for chunk in chunks:
        assert not ("MIDONLY" in chunk.text and "SMALLONLY" in chunk.text)
        assert len(chunk.text.split()) <= HARD_CEILING
    mids = [chunk for chunk in chunks if chunk.scheme_id == MID]
    smalls = [chunk for chunk in chunks if chunk.scheme_id == SMALL]
    assert mids and smalls
    assert all(chunk.scheme_id == MID and "SMALLONLY" not in chunk.text for chunk in mids)
    assert all(chunk.scheme_id == SMALL and "MIDONLY" not in chunk.text for chunk in smalls)
    assert all(chunk.topic == ChunkTopic.general for chunk in mids + smalls)
    process = [chunk for chunk in chunks if chunk.scheme_id is None]
    assert len(process) >= 1
    assert all(chunk.topic == ChunkTopic.process for chunk in process)
    assert any("capital gains statement" in chunk.text for chunk in process)
    assert all(len(chunk.text.split()) < 250 for chunk in process)


def test_holdings_and_returns_noise_produce_no_chunk() -> None:
    prose = """
3Y annualised
1M
6M
1Y
3Y
5Y
All
Holdings (
81
)
Name
Sector
Instruments
Assets
Repo
Unspecified
Repo
7.02%
The Federal Bank Ltd
Financial
Equity
4.31%
Fund returns
Understand terms
Annualised returns
Absolute returns
HDFC Multi Cap Fund Direct Growth HDFC Defence Fund Direct Growth HDFC Technology Fund Direct Growth
"""
    groww = _document(
        MID,
        prose,
        "https://groww.in/mutual-funds/hdfc-mid-cap-fund-direct-growth",
        headings=["Holdings ( 81 )", "Understand terms", "Returns and rankings"],
    )
    # Groww scheme pages are skipped entirely after fact extraction.
    assert chunk_document(groww, fetched_at=FETCHED_AT) == []

    amc = _document(
        MID,
        prose,
        "https://www.hdfcfund.com/explore/mutual-funds/hdfc-mid-cap-fund/direct",
        headings=["Holdings ( 81 )", "Understand terms", "Returns and rankings"],
    )
    assert "Federal Bank" not in clean_prose(amc)
    assert "1Y" not in clean_prose(amc)
    assert chunk_document(amc, fetched_at=FETCHED_AT) == []


def test_short_process_faq_stays_one_chunk() -> None:
    prose = (
        "FAQs 1. What is an Account Statement (AS)? An Account Statement (AS) is "
        "a consolidated document that provides a detailed summary of all mutual "
        "fund transactions carried out by an investor including purchases and redemptions."
    )
    document = _document(
        None,
        prose,
        "https://www.hdfcfund.com/services/consolidated-account-statement",
        headings=["FAQs"],
    )
    chunks = chunk_document(document, fetched_at=FETCHED_AT)
    assert len(chunks) == 1
    assert chunks[0].topic == ChunkTopic.process
    assert len(chunks[0].text.split()) < 250
    assert "Account Statement" in chunks[0].text


def test_useful_amc_objective_is_kept() -> None:
    prose = (
        "About HDFC Mid Cap Fund An open ended equity scheme predominantly investing "
        "in mid cap stocks. Investment Objective: To seek long-term capital appreciation "
        "by investing predominantly in mid cap companies. Investors should read the "
        "scheme documents carefully before investing and understand market risks."
    )
    document = _document(
        MID,
        prose,
        "https://www.hdfcfund.com/explore/mutual-funds/hdfc-mid-cap-fund/direct",
        headings=["About HDFC Mid Cap Fund", "Investment Objective"],
    )
    chunks = chunk_document(document, fetched_at=FETCHED_AT)
    assert chunks
    assert all("mid cap" in chunk.text.casefold() for chunk in chunks)
    assert all("1Y" not in chunk.text for chunk in chunks)


def test_long_cleaned_section_can_overlap() -> None:
    sentence = "The scheme seeks long-term capital appreciation through mid-sized companies. "
    prose = "About the fund. " + (sentence * 80)
    pieces = chunk_text(prose, MID)
    assert len(pieces) >= 2
    first, second = pieces[0].split(), pieces[1].split()
    assert first[-OVERLAP_WORDS:] == second[:OVERLAP_WORDS]


def test_naive_timestamp_is_rejected() -> None:
    document = _document(
        MID,
        "About the fund. " + ("Useful residual prose about the scheme objective. " * 20),
        "https://www.hdfcfund.com/explore/mutual-funds/hdfc-mid-cap-fund/direct",
    )
    with pytest.raises(ValueError, match="timezone-aware"):
        chunk_documents([document], fetched_at=datetime(2026, 12, 4))
