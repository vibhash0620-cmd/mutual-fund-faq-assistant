"""Fetcher tests. HTTP is mocked; these do not call Groww or HDFC."""

import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path

import httpx
import pytest

from src.config_loader import load_config
from src.ingest.fetch import (
    FetchRole,
    FetchTarget,
    corpus_targets,
    default_client,
    fetch_corpus,
    fetch_target,
    update_manifest,
)


def _client(handler) -> httpx.Client:
    return httpx.Client(transport=httpx.MockTransport(handler), follow_redirects=True)


def _norm(url: object) -> str:
    return str(url).rstrip("/")


def _marked(request: httpx.Request) -> bytes:
    return f"ONLY::{request.url}".encode()


def test_corpus_targets_are_one_document_each() -> None:
    config = load_config()
    targets = corpus_targets(config)

    assert len(targets) == 12
    assert len({target.url for target in targets}) == 12

    for scheme in config.schemes:
        scheme_targets = [target for target in targets if target.scheme_id == scheme.scheme_id]
        assert [target.role for target in scheme_targets] == [FetchRole.groww, FetchRole.factsheet]
        assert scheme_targets[0].url == str(scheme.groww_url)
        assert scheme_targets[1].url == str(scheme.factsheet_url)
        assert "\n" not in scheme_targets[0].url
        assert scheme_targets[0].url != scheme_targets[1].url

    process = [target for target in targets if target.role == FetchRole.process]
    assert [target.url for target in process] == [str(page.url) for page in config.policy.process_pages]
    assert all(target.scheme_id is None for target in process)


def test_blank_factsheet_is_not_fetched() -> None:
    config = load_config()
    scheme = config.schemes[0].model_copy(update={"factsheet_url": None})
    trimmed = config.model_copy(update={"schemes": (scheme,)})

    targets = [target for target in corpus_targets(trimmed) if target.scheme_id == scheme.scheme_id]

    assert [target.role for target in targets] == [FetchRole.groww]


def test_default_client_follows_redirects() -> None:
    client = default_client()
    try:
        assert client.follow_redirects is True
    finally:
        client.close()


def test_success_records_status_hash_time_and_saves_bytes(tmp_path: Path) -> None:
    body = b"<html>expense ratio 0.76%</html>"
    when = datetime(2026, 12, 4, 12, 30, 45, 123456, tzinfo=timezone.utc)
    target = FetchTarget(
        scheme_id="hdfc-mid-cap-direct-growth",
        role=FetchRole.groww,
        url="https://groww.in/mutual-funds/hdfc-mid-cap-fund-direct-growth",
    )

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, content=body)

    with _client(handler) as client:
        record = fetch_target(target, client=client, raw_root=tmp_path, fetched_at=when)

    assert record.ok is True
    assert record.status_code == 200
    assert record.error is None
    assert record.final_url == target.url
    assert record.fetched_at == when
    assert record.content_hash == hashlib.sha256(body).hexdigest()
    assert record.path == "hdfc-mid-cap-direct-growth/groww-20261204T123045123456Z.html"
    assert (tmp_path / record.path).read_bytes() == body


def test_pdf_body_is_stored_as_pdf(tmp_path: Path) -> None:
    body = b"%PDF-1.7 factsheet"
    target = FetchTarget(
        scheme_id="hdfc-large-cap-direct-growth",
        role=FetchRole.factsheet,
        url="https://www.hdfcfund.com/factsheet",
    )

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, content=body, headers={"content-type": "application/pdf"})

    with _client(handler) as client:
        record = fetch_target(target, client=client, raw_root=tmp_path)

    assert record.path is not None
    assert record.path.endswith(".pdf")
    assert (tmp_path / record.path).read_bytes() == body


def test_redirect_records_the_final_url(tmp_path: Path) -> None:
    landed = "https://www.hdfcfund.com/explore/mutual-funds/hdfc-mid-cap-fund/direct"
    target = FetchTarget(
        scheme_id="hdfc-mid-cap-direct-growth",
        role=FetchRole.factsheet,
        url="https://www.hdfcfund.com/start",
    )

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/start":
            return httpx.Response(302, headers={"location": landed})
        return httpx.Response(200, content=b"<html>official</html>")

    with _client(handler) as client:
        record = fetch_target(target, client=client, raw_root=tmp_path)

    assert record.ok is True
    assert record.status_code == 200
    assert record.final_url == landed
    assert record.requested_url == target.url
    assert (tmp_path / record.path).read_bytes() == b"<html>official</html>"


def test_process_page_uses_process_directory(tmp_path: Path) -> None:
    page = load_config().policy.process_pages[0]
    target = FetchTarget(scheme_id=None, role=FetchRole.process, url=str(page.url), topic=page.topic)

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, content=b"<html>download the statement</html>")

    with _client(handler) as client:
        record = fetch_target(target, client=client, raw_root=tmp_path)

    assert record.scheme_id is None
    assert record.topic == "account_statement"
    assert record.path is not None
    assert record.path.startswith("process/process-account-statement-")
    assert record.path.endswith(".html")


def test_http_errors_and_empty_body_are_recorded_without_stopping(tmp_path: Path) -> None:
    config = load_config()
    targets = corpus_targets(config)
    failed_url = targets[0].url
    empty_url = targets[1].url
    manifest = tmp_path / "manifest.json"
    calls: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(str(request.url))
        if _norm(request.url) == _norm(failed_url):
            return httpx.Response(503, content=b"down")
        if _norm(request.url) == _norm(empty_url):
            return httpx.Response(200, content=b"")
        return httpx.Response(200, content=_marked(request))

    with _client(handler) as client:
        records = fetch_corpus(
            config,
            raw_root=tmp_path / "raw",
            manifest_path=manifest,
            client=client,
        )

    assert len(records) == len(targets) == len(calls)
    by_url = {record.requested_url: record for record in records}

    failed = by_url[failed_url]
    assert failed.ok is False
    assert failed.status_code == 503
    assert failed.error == "HTTP 503"
    assert failed.content_hash == hashlib.sha256(b"down").hexdigest()
    assert failed.path is not None
    assert "/failed/" in failed.path
    assert ((tmp_path / "raw") / failed.path).read_bytes() == b"down"

    empty = by_url[empty_url]
    assert empty.ok is False
    assert empty.status_code == 200
    assert empty.error == "empty body"
    assert empty.path is None
    assert empty.content_hash == hashlib.sha256(b"").hexdigest()

    for record in records:
        if record.requested_url in {failed_url, empty_url}:
            continue
        assert record.ok is True
        saved = ((tmp_path / "raw") / record.path).read_bytes()
        assert saved.count(b"ONLY::") == 1
        assert record.requested_url.encode() in saved or str(record.final_url).encode() in saved
        assert b"down" not in saved

    payload = json.loads(manifest.read_text(encoding="utf-8"))
    failure_urls = {item["requested_url"] for item in payload["failures"]}
    assert failure_urls == {failed_url, empty_url}
    assert len(payload["sources"]) == len(targets)


def test_transport_error_is_recorded_and_the_next_url_continues(tmp_path: Path) -> None:
    first = FetchTarget(
        scheme_id="hdfc-mid-cap-direct-growth",
        role=FetchRole.groww,
        url="https://groww.in/down",
    )
    second = FetchTarget(
        scheme_id="hdfc-small-cap-direct-growth",
        role=FetchRole.groww,
        url="https://groww.in/ok",
    )

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/down":
            raise httpx.ConnectError("connection refused")
        return httpx.Response(200, content=b"small-cap page")

    with _client(handler) as client:
        failed = fetch_target(first, client=client, raw_root=tmp_path)
        fetched = fetch_target(second, client=client, raw_root=tmp_path)

    assert failed.ok is False
    assert failed.status_code is None
    assert failed.final_url is None
    assert failed.path is None
    assert "ConnectError" in (failed.error or "")
    assert fetched.ok is True
    assert (tmp_path / fetched.path).read_bytes() == b"small-cap page"


def test_rerun_updates_manifest_without_duplicating_or_concatenating(tmp_path: Path) -> None:
    raw = tmp_path / "raw"
    manifest = tmp_path / "manifest.json"
    manifest.write_text(json.dumps({"fact_counts": {"keep": 2}}) + "\n", encoding="utf-8")
    when = datetime(2026, 12, 4, 9, 0, 0, tzinfo=timezone.utc)
    target = FetchTarget(
        scheme_id="hdfc-mid-cap-direct-growth",
        role=FetchRole.groww,
        url="https://groww.in/mutual-funds/hdfc-mid-cap-fund-direct-growth",
    )
    other = FetchTarget(
        scheme_id="hdfc-large-cap-direct-growth",
        role=FetchRole.groww,
        url="https://groww.in/mutual-funds/hdfc-large-cap-fund-direct-growth",
    )

    def fail(request: httpx.Request) -> httpx.Response:
        return httpx.Response(404, content=b"missing-a")

    def succeed(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, content=b"page-" + request.url.host.encode())

    with _client(fail) as client:
        first = fetch_target(target, client=client, raw_root=raw, fetched_at=when)
    update_manifest([first], manifest)

    with _client(succeed) as client:
        kept = fetch_target(other, client=client, raw_root=raw, fetched_at=when)
        second = fetch_target(target, client=client, raw_root=raw, fetched_at=when)
    update_manifest([kept, second], manifest)

    assert first.path != second.path
    assert (raw / first.path).read_bytes() == b"missing-a"
    assert (raw / second.path).read_bytes() == b"page-groww.in"
    assert b"page-groww.in" not in (raw / first.path).read_bytes()

    payload = json.loads(manifest.read_text(encoding="utf-8"))
    assert payload["fact_counts"] == {"keep": 2}
    urls = [item["requested_url"] for item in payload["sources"]]
    assert urls.count(target.url) == 1
    assert urls.count(other.url) == 1
    assert payload["failures"] == []
    updated = next(item for item in payload["sources"] if item["requested_url"] == target.url)
    assert updated["ok"] is True
    assert updated["status_code"] == 200
    assert updated["content_hash"] == hashlib.sha256(b"page-groww.in").hexdigest()


def test_naive_timestamp_is_rejected(tmp_path: Path) -> None:
    target = FetchTarget(
        scheme_id="hdfc-mid-cap-direct-growth",
        role=FetchRole.groww,
        url="https://groww.in/mutual-funds/hdfc-mid-cap-fund-direct-growth",
    )

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, content=b"x")

    with _client(handler) as client:
        with pytest.raises(ValueError, match="timezone-aware"):
            fetch_target(
                target,
                client=client,
                raw_root=tmp_path,
                fetched_at=datetime(2026, 12, 4, 12, 0, 0),
            )


@pytest.mark.parametrize("status", [404, 500])
def test_client_error_and_server_error_are_failures(status: int, tmp_path: Path) -> None:
    target = FetchTarget(
        scheme_id="hdfc-silver-etf-fof-direct-growth",
        role=FetchRole.groww,
        url="https://groww.in/mutual-funds/hdfc-silver-etf-fof-direct-growth",
    )

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(status, content=b"nope")

    with _client(handler) as client:
        record = fetch_target(target, client=client, raw_root=tmp_path)

    assert record.ok is False
    assert record.status_code == status
    assert record.error == f"HTTP {status}"
    assert record.path is not None
    assert "/failed/" in record.path
