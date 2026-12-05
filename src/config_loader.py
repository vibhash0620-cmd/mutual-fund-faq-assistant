"""Load scheme and policy YAML once. Missing ids or required URLs fail immediately."""

from functools import lru_cache
from pathlib import Path

import yaml
from pydantic import ValidationError

from src.models import AppConfig, PolicyConfig, SchemeConfig

ROOT = Path(__file__).resolve().parents[1]
SCHEMES_PATH = ROOT / "config" / "schemes.yaml"
POLICY_PATH = ROOT / "config" / "policy.yaml"


class ConfigError(ValueError):
    """Raised when scheme or policy config is missing required data."""


def schemes_from_mapping(raw: object) -> tuple[SchemeConfig, ...]:
    if not isinstance(raw, dict) or not isinstance(raw.get("schemes"), list):
        raise ConfigError("schemes.yaml must contain a schemes list")
    items = raw["schemes"]
    if not items:
        raise ConfigError("schemes list is empty")

    schemes: list[SchemeConfig] = []
    seen: set[str] = set()
    for index, item in enumerate(items, start=1):
        if not isinstance(item, dict):
            raise ConfigError(f"scheme {index} is not a mapping")
        scheme_id = str(item.get("scheme_id") or "").strip()
        if not scheme_id:
            raise ConfigError(f"scheme {index} is missing scheme_id")
        if not str(item.get("groww_url") or "").strip():
            raise ConfigError(f"scheme {scheme_id} is missing groww_url")
        if scheme_id in seen:
            raise ConfigError(f"duplicate scheme_id: {scheme_id}")
        seen.add(scheme_id)
        payload = dict(item)
        if payload.get("factsheet_url") == "":
            payload["factsheet_url"] = None
        try:
            scheme = SchemeConfig.model_validate(payload)
        except ValidationError as exc:
            raise ConfigError(f"scheme {scheme_id} is invalid") from exc
        if scheme.display_name not in scheme.aliases:
            raise ConfigError(f"scheme {scheme_id} aliases must include the display name")
        if not any(alias != scheme.display_name for alias in scheme.aliases):
            raise ConfigError(f"scheme {scheme_id} needs a short alias besides the display name")
        schemes.append(scheme)
    return tuple(schemes)


def policy_from_mapping(raw: object) -> PolicyConfig:
    if not isinstance(raw, dict):
        raise ConfigError("policy.yaml must be a mapping")
    if not str(raw.get("disclaimer") or "").strip():
        raise ConfigError("missing disclaimer")
    if not str(raw.get("educational_url") or "").strip():
        raise ConfigError("missing educational_url")
    pages = raw.get("process_pages")
    if not isinstance(pages, list) or not pages:
        raise ConfigError("missing process_pages")
    for index, page in enumerate(pages, start=1):
        if not isinstance(page, dict) or not str(page.get("url") or "").strip():
            raise ConfigError(f"process page {index} is missing url")
    allowlist = raw.get("citation_allowlist")
    if not isinstance(allowlist, dict):
        raise ConfigError("missing citation_allowlist")
    groww_urls = allowlist.get("groww_urls")
    if not isinstance(groww_urls, list) or not groww_urls:
        raise ConfigError("missing citation_allowlist.groww_urls")
    if any(not str(url or "").strip() for url in groww_urls):
        raise ConfigError("citation_allowlist.groww_urls contains an empty URL")
    try:
        return PolicyConfig.model_validate(raw)
    except ValidationError as exc:
        raise ConfigError("policy.yaml is invalid") from exc


@lru_cache(maxsize=1)
def load_config() -> AppConfig:
    if not SCHEMES_PATH.is_file():
        raise ConfigError(f"missing {SCHEMES_PATH}")
    if not POLICY_PATH.is_file():
        raise ConfigError(f"missing {POLICY_PATH}")
    schemes_raw = yaml.safe_load(SCHEMES_PATH.read_text(encoding="utf-8"))
    policy_raw = yaml.safe_load(POLICY_PATH.read_text(encoding="utf-8"))
    return AppConfig(
        schemes=schemes_from_mapping(schemes_raw),
        policy=policy_from_mapping(policy_raw),
    )
