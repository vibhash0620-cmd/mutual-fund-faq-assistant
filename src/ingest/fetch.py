"""Download one corpus document per request.

Each Groww page, configured factsheet, and process page is fetched on its
own. Bodies are stored under ``data/raw/<scheme_id>/``. Process pages have
no scheme id, so they are stored under ``data/raw/process/``.

HTTP 4xx/5xx responses, empty bodies, and transport errors are recorded in
``data/manifest.json`` and do not stop the remaining URLs. A failed body,
when one was returned, is saved under that document's ``failed/`` folder so
a later parse step can ignore it. Pages are never concatenated.
"""

import hashlib
import json
import re
from datetime import datetime, timezone
from enum import Enum
from pathlib import Path

import httpx
from pydantic import BaseModel, ConfigDict, Field, field_validator

from src.config_loader import ROOT, load_config
from src.models import AppConfig

DATA_DIR = ROOT / "data"
RAW_ROOT = DATA_DIR / "raw"
MANIFEST_PATH = DATA_DIR / "manifest.json"

DEFAULT_TIMEOUT = httpx.Timeout(30.0, connect=10.0)
DEFAULT_HEADERS = {
    "User-Agent": "MutualFundFAQ/0.1 (facts-only corpus ingest)",
    "Accept": "text/html,application/xhtml+xml,application/pdf;q=0.9,*/*;q=0.8",
}

_STAMP = re.compile(r"^\d{8}T\d{12}Z$")
_SLUG = re.compile(r"[^a-z0-9]+")


class FetchRole(str, Enum):
    groww = "groww"
    factsheet = "factsheet"
    process = "process"


class FetchTarget(BaseModel):
    """One URL. One request. Never a combined document."""

    model_config = ConfigDict(extra="forbid")

    scheme_id: str | None = None
    role: FetchRole
    url: str = Field(min_length=1)
    topic: str | None = None

    @field_validator("scheme_id")
    @classmethod
    def scheme_id_is_one_segment(cls, value: str | None) -> str | None:
        if value is None:
            return None
        if not value.strip() or value in {".", ".."} or "/" in value or "\\" in value:
            raise ValueError("scheme_id must be a single path segment")
        return value


class FetchRecord(BaseModel):
    """Outcome of a single GET, including failures."""

    model_config = ConfigDict(extra="forbid")

    scheme_id: str | None = None
    role: FetchRole
    topic: str | None = None
    requested_url: str = Field(min_length=1)
    final_url: str | None = None
    status_code: int | None = None
    content_hash: str | None = None
    fetched_at: datetime
    path: str | None = None
    ok: bool
    error: str | None = None

    @field_validator("fetched_at")
    @classmethod
    def fetched_at_is_utc(cls, value: datetime) -> datetime:
        if value.tzinfo is None:
            raise ValueError("fetched_at must be timezone-aware")
        return value.astimezone(timezone.utc)

    @field_validator("scheme_id")
    @classmethod
    def scheme_id_is_one_segment(cls, value: str | None) -> str | None:
        return FetchTarget.scheme_id_is_one_segment(value)


def corpus_targets(config: AppConfig | None = None) -> list[FetchTarget]:
    """Groww page, then factsheet, for each scheme, then each process page."""

    config = config or load_config()
    targets: list[FetchTarget] = []
    for scheme in config.schemes:
        targets.append(
            FetchTarget(
                scheme_id=scheme.scheme_id,
                role=FetchRole.groww,
                url=str(scheme.groww_url),
            )
        )
        if scheme.factsheet_url is not None:
            targets.append(
                FetchTarget(
                    scheme_id=scheme.scheme_id,
                    role=FetchRole.factsheet,
                    url=str(scheme.factsheet_url),
                )
            )
    for page in config.policy.process_pages:
        targets.append(
            FetchTarget(
                scheme_id=None,
                role=FetchRole.process,
                url=str(page.url),
                topic=page.topic,
            )
        )
    return targets


def _selected_targets(config: AppConfig, schemes: list[str] | None) -> list[FetchTarget]:
    targets = corpus_targets(config)
    if schemes is None:
        return targets
    chosen = {scheme.strip() for scheme in schemes if scheme.strip()}
    known = {scheme.scheme_id for scheme in config.schemes}
    unknown = chosen - known
    if unknown:
        raise ValueError(f"unknown scheme_id: {', '.join(sorted(unknown))}")
    return [target for target in targets if target.scheme_id is None or target.scheme_id in chosen]


def default_client() -> httpx.Client:
    """Client that follows redirects so ``final_url`` is the landed URL."""

    return httpx.Client(
        timeout=DEFAULT_TIMEOUT,
        headers=DEFAULT_HEADERS,
        follow_redirects=True,
    )


def fetch_url(url: str, *, client: httpx.Client) -> httpx.Response:
    """GET a single URL. Does not request or join any other page."""

    return client.get(url)


def fetch_target(
    target: FetchTarget,
    *,
    client: httpx.Client,
    raw_root: Path = RAW_ROOT,
    fetched_at: datetime | None = None,
) -> FetchRecord:
    """GET one target, store its body, and return a record. Does not raise on HTTP failure."""

    moment = _as_utc(fetched_at)
    try:
        response = fetch_url(target.url, client=client)
    except httpx.HTTPError as exc:
        return _record(target, moment, ok=False, error=f"{exc.__class__.__name__}: {exc}")

    body = response.content
    final_url = str(response.url)
    status_code = response.status_code
    content_hash = hashlib.sha256(body).hexdigest()
    error: str | None = None
    ok = True
    if status_code >= 400:
        ok = False
        error = f"HTTP {status_code}"
    elif not body:
        ok = False
        error = "empty body"

    path: str | None = None
    if body:
        destination = _destination(
            raw_root,
            target,
            moment,
            _extension(response.headers.get("content-type"), final_url, body),
            failed=not ok,
        )
        written = _write_new(destination, body)
        path = written.relative_to(raw_root).as_posix()

    return _record(
        target,
        moment,
        ok=ok,
        error=error,
        final_url=final_url,
        status_code=status_code,
        content_hash=content_hash,
        path=path,
    )


def fetch_corpus(
    config: AppConfig | None = None,
    *,
    raw_root: Path | None = None,
    manifest_path: Path | None = None,
    client: httpx.Client | None = None,
    schemes: list[str] | None = None,
) -> list[FetchRecord]:
    """Fetch every configured URL. One failure does not cancel the others.

    ``schemes`` limits the run to those scheme ids. Process pages are still
    fetched, because they are not tied to one scheme. A caller-supplied
    client should follow redirects. Otherwise ``final_url`` is whatever that
    client landed on.
    """

    config = config or load_config()
    raw_root = raw_root or RAW_ROOT
    manifest_path = manifest_path or MANIFEST_PATH
    owns_client = client is None
    if client is None:
        client = default_client()

    records: list[FetchRecord] = []
    try:
        for target in _selected_targets(config, schemes):
            records.append(fetch_target(target, client=client, raw_root=raw_root))
    finally:
        if owns_client:
            client.close()

    update_manifest(records, manifest_path)
    return records


def update_manifest(records: list[FetchRecord], path: Path = MANIFEST_PATH) -> None:
    """Insert or replace fetch rows. Other manifest keys are left in place.

    Sources are keyed by ``(scheme_id, role, requested_url)``, so a second
    run updates that URL instead of appending a duplicate. ``failures`` is
    rebuilt from sources that are not ok.
    """

    existing = _read_manifest(path)
    sources_in = existing.get("sources", [])
    if not isinstance(sources_in, list):
        raise ValueError(f"{path} sources must be a list")

    by_key: dict[str, dict] = {}
    for item in sources_in:
        if isinstance(item, dict):
            by_key[_source_key(item)] = item
    for record in records:
        by_key[_record_key(record)] = record.model_dump(mode="json")

    sources = sorted(by_key.values(), key=_sort_key)
    existing["sources"] = sources
    existing["failures"] = [item for item in sources if not item.get("ok")]
    _write_manifest(path, existing)


def _record(
    target: FetchTarget,
    fetched_at: datetime,
    *,
    ok: bool,
    error: str | None,
    final_url: str | None = None,
    status_code: int | None = None,
    content_hash: str | None = None,
    path: str | None = None,
) -> FetchRecord:
    return FetchRecord(
        scheme_id=target.scheme_id,
        role=target.role,
        topic=target.topic,
        requested_url=target.url,
        final_url=final_url,
        status_code=status_code,
        content_hash=content_hash,
        fetched_at=fetched_at,
        path=path,
        ok=ok,
        error=error,
    )


def _as_utc(value: datetime | None) -> datetime:
    if value is None:
        return datetime.now(timezone.utc)
    if value.tzinfo is None:
        raise ValueError("fetched_at must be timezone-aware")
    return value.astimezone(timezone.utc)


def _extension(content_type: str | None, url: str, body: bytes) -> str:
    kind = (content_type or "").lower()
    path = url.lower().split("?", 1)[0]
    if body.startswith(b"%PDF") or "pdf" in kind or path.endswith(".pdf"):
        return ".pdf"
    return ".html"


def _destination(
    raw_root: Path,
    target: FetchTarget,
    fetched_at: datetime,
    extension: str,
    *,
    failed: bool,
) -> Path:
    folder_name = target.scheme_id or "process"
    parts = [_safe_segment(folder_name)]
    if failed:
        parts.append("failed")
    if target.role == FetchRole.process:
        stem = "process-" + _slug(target.topic or "page")
    else:
        stem = target.role.value
    stamp = _stamp(fetched_at)
    if _STAMP.fullmatch(stamp) is None:
        raise ValueError(f"bad fetch timestamp: {stamp}")
    return raw_root.joinpath(*parts, f"{stem}-{stamp}{extension}")


def _write_new(destination: Path, body: bytes) -> Path:
    """Write a new file. Never append, so two fetches cannot become one page."""

    destination.parent.mkdir(parents=True, exist_ok=True)
    candidate = destination
    suffix = 2
    while candidate.exists():
        candidate = destination.with_name(f"{destination.stem}-{suffix}{destination.suffix}")
        suffix += 1
    candidate.write_bytes(body)
    return candidate


def _safe_segment(value: str) -> str:
    if not value or value in {".", ".."} or "/" in value or "\\" in value:
        raise ValueError(f"unsafe path segment: {value!r}")
    return value


def _slug(value: str) -> str:
    slug = _SLUG.sub("-", value.lower()).strip("-")
    return slug or "page"


def _stamp(value: datetime) -> str:
    moment = value.astimezone(timezone.utc)
    return moment.strftime("%Y%m%dT%H%M%S") + f"{moment.microsecond:06d}Z"


def _record_key(record: FetchRecord) -> str:
    return f"{record.scheme_id or ''}|{record.role.value}|{record.requested_url}"


def _source_key(item: dict) -> str:
    return f"{item.get('scheme_id') or ''}|{item.get('role') or ''}|{item.get('requested_url') or ''}"


def _sort_key(item: dict) -> tuple:
    scheme_id = item.get("scheme_id")
    return (
        scheme_id is None,
        scheme_id or "",
        item.get("role") or "",
        item.get("requested_url") or "",
    )


def _read_manifest(path: Path) -> dict:
    if not path.is_file():
        return {}
    loaded = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(loaded, dict):
        raise ValueError(f"{path} must contain a JSON object")
    return loaded


def _write_manifest(path: Path, payload: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    temporary.replace(path)
