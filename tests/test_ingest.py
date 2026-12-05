"""Index writer and ingest reruns. HTTP and embeddings are faked."""

import json
from pathlib import Path

import httpx

from src.config_loader import load_config
from src.ingest.fetch import FetchRole, corpus_targets
from src.ingest.index import read_facts
from src.ingest.pipeline import run_ingest
from src.models import FactField


def _html(ratio: str, prose: str) -> bytes:
    return (
        "<html><body>"
        "<table>"
        f"<tr><th>Expense ratio</th><td>{ratio}</td></tr>"
        "<tr><th>Exit load</th><td>1% if redeemed within 1 year</td></tr>"
        "<tr><th>Minimum SIP</th><td>Rs 100</td></tr>"
        "</table>"
        f"<h2>About this scheme</h2><p>{prose}</p>"
        "</body></html>"
    ).encode()


def _process_html() -> bytes:
    return (
        b"<html><body><h1>Download account statement</h1>"
        b"<h2>FAQs</h2>"
        b"<p>What is an Account Statement? An Account Statement is a consolidated "
        b"document that summarizes mutual fund transactions for an investor.</p>"
        b"<p>How do I download a capital gains statement? Open the official portal "
        b"and request the capital gains statement by email for your folio.</p>"
        b"</body></html>"
    )


def _handler(groww_ratio: str, failed_url: str):
    pages = {}
    for target in corpus_targets():
        if target.role == FetchRole.process:
            pages[target.url.rstrip("/")] = _process_html()
        elif target.role == FetchRole.factsheet:
            pages[target.url.rstrip("/")] = _html(
                "0.73%",
                (
                    "This official page explains the investment objective and how the "
                    "scheme allocates across market-cap segments for long-term investors. "
                    "Read the scheme information document before investing. "
                )
                * 4,
            )
        else:
            # Groww residual is mostly noise after cleaning; include a holdings block
            # so the chunker can strip it. Facts still come from the table above.
            pages[target.url.rstrip("/")] = (
                "<html><body>"
                "<table>"
                f"<tr><th>Expense ratio</th><td>{groww_ratio}</td></tr>"
                "<tr><th>Exit load</th><td>1% if redeemed within 1 year</td></tr>"
                "<tr><th>Minimum SIP</th><td>Rs 100</td></tr>"
                "</table>"
                "<h2>Holdings ( 81 )</h2>"
                "<p>Name Sector Instruments Assets Repo Unspecified Repo 7.02% "
                "Federal Bank Ltd Financial Equity 4.31%</p>"
                "<h2>Returns and rankings</h2>"
                "<p>3Y annualised 1M 6M 1Y 3Y 5Y Fund returns 12.3%</p>"
                "</body></html>"
            ).encode()

    def handle(request: httpx.Request) -> httpx.Response:
        url = str(request.url).rstrip("/")
        if url == failed_url.rstrip("/"):
            return httpx.Response(503, content=b"down")
        body = pages.get(url)
        if body is None:
            return httpx.Response(404, content=b"missing")
        return httpx.Response(200, content=body)

    return handle


def _embedder(texts: list[str]) -> list[list[float]]:
    return [[float(len(text)), 1.0, 0.0] for text in texts]


def _run(tmp_path: Path, groww_ratio: str, failed_url: str):
    raw = tmp_path / "raw"
    manifest = tmp_path / "manifest.json"
    facts = tmp_path / "facts.jsonl"
    chroma = tmp_path / "chroma"
    with httpx.Client(transport=httpx.MockTransport(_handler(groww_ratio, failed_url)), follow_redirects=True) as client:
        return run_ingest(
            schemes=None,
            client=client,
            raw_root=raw,
            manifest_path=manifest,
            facts_path=facts,
            chroma_path=chroma,
            embedder=_embedder,
        )


def test_ingest_records_facts_chunks_and_a_failed_url(tmp_path: Path) -> None:
    config = load_config()
    failed_url = str(config.schemes[0].groww_url)
    checked = config.schemes[1]
    result = _run(tmp_path, "0.80%", failed_url)

    groww_urls = {str(scheme.groww_url) for scheme in config.schemes}
    listed = {item["requested_url"] for item in json.loads((tmp_path / "manifest.json").read_text(encoding="utf-8"))["sources"]}
    assert groww_urls <= listed
    payload = json.loads((tmp_path / "manifest.json").read_text(encoding="utf-8"))
    for source in payload["sources"]:
        if source["requested_url"] in groww_urls:
            assert source["status_code"] is not None
            assert source["fetched_at"]
    failure_urls = {item["requested_url"] for item in payload["failures"]}
    assert failed_url in failure_urls
    assert len(result.fetches) == 12

    rows = read_facts(tmp_path / "facts.jsonl")
    keys = [(row.scheme_id, row.field.value, str(row.source_url)) for row in rows]
    assert len(keys) == len(set(keys))
    checked_rows = [row for row in rows if row.scheme_id == checked.scheme_id and row.field == FactField.expense_ratio]
    by_url = {str(row.source_url): row.value_text for row in checked_rows}
    assert by_url[str(checked.groww_url)] == "0.80%"
    assert by_url[str(checked.factsheet_url)] == "0.73%"
    assert not any(str(row.source_url) == failed_url for row in rows)

    exit_load = next(
        row for row in rows if row.scheme_id == checked.scheme_id and row.field == FactField.exit_load and "groww.in" in str(row.source_url)
    )
    sip = next(
        row for row in rows if row.scheme_id == checked.scheme_id and row.field == FactField.min_sip and "groww.in" in str(row.source_url)
    )
    saved = next((tmp_path / "raw").rglob("*.html"))
    # The checked scheme's raw page is one of the saved files. Match the value against the page that contains it.
    raw_pages = [(path.read_text(encoding="utf-8")) for path in (tmp_path / "raw").rglob("*.html")]
    assert any(exit_load.value_text in page and sip.value_text in page and "0.80%" in page for page in raw_pages)
    assert all(row.field != FactField.benchmark for row in rows if row.scheme_id == checked.scheme_id)

    process = [chunk for chunk in result.chunks if chunk.scheme_id is None]
    assert process
    assert all(chunk.topic.value == "process" for chunk in process)
    assert any(str(chunk.source_url).startswith("https://www.hdfcfund.com/") for chunk in process)
    assert saved


def test_rerun_updates_fact_keys_without_duplicating(tmp_path: Path) -> None:
    config = load_config()
    failed_url = str(config.schemes[0].groww_url)
    checked = config.schemes[1]
    _run(tmp_path, "0.80%", failed_url)
    _run(tmp_path, "0.70%", failed_url)

    rows = read_facts(tmp_path / "facts.jsonl")
    keys = [(row.scheme_id, row.field.value, str(row.source_url)) for row in rows]
    assert len(keys) == len(set(keys))
    groww_ratio = [
        row.value_text
        for row in rows
        if row.scheme_id == checked.scheme_id
        and row.field == FactField.expense_ratio
        and str(row.source_url) == str(checked.groww_url)
    ]
    assert groww_ratio == ["0.70%"]
