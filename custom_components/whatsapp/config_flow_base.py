"""Reusable Home Assistant ConfigFlow base patterns for Supervisor + Zeroconf add-on integrations."""

from __future__ import annotations

import asyncio
import os
from typing import Any


async def probe_candidate_hosts(
    candidates: list[str], port: int, timeout: float = 0.3
) -> str | None:
    """Probe a prioritized list of candidate hostnames and return the first reachable host."""
    for candidate in candidates:
        try:
            _, writer = await asyncio.wait_for(
                asyncio.open_connection(candidate, port),
                timeout=timeout,
            )
            writer.close()
            await writer.wait_closed()
            return candidate
        except OSError:
            continue
    return None


def read_local_api_token(token_filename: str = ".api_token") -> str:
    """Read local shared API token from /data when running inside Supervisor/HA."""
    data_dir = "/data" if os.name != "nt" else os.path.abspath("data")
    token_path = os.path.join(data_dir, token_filename)
    if not os.path.isfile(token_path):
        return ""
    try:
        with open(token_path, encoding="utf-8") as handle:
            return handle.read().strip()
    except OSError:
        return ""


def normalize_hassio_discovery(discovery_info: Any) -> dict[str, Any]:
    """Normalize Hass.io Supervisor discovery info across HA versions (dict or HassioServiceInfo)."""
    config = getattr(discovery_info, "config", None)
    if config is None and isinstance(discovery_info, dict):
        config = discovery_info.get("config", discovery_info)
    if not isinstance(config, dict):
        return {}
    return dict(config)


def is_hassio_environment(hass: Any) -> bool:
    """Return True when Home Assistant is running under Supervisor (Hass.io)."""
    if hass is None:
        return False
    try:
        from homeassistant.components.hassio import is_hassio  # type: ignore[attr-defined]

        return bool(is_hassio(hass))
    except (ImportError, AttributeError):
        return False


def discover_companion_entries(
    hass: Any,
    domain_fields: dict[str, tuple[str, ...]] | None = None,
) -> dict[str, dict[str, Any]]:
    """Auto-discover configured companion integrations from hass.config_entries."""
    if hass is None:
        return {}
    targets = domain_fields or {
        "mcphub": ("api_url", "api_key"),
        "paseo": ("url", "api_key"),
        "agy_headless": ("url", "api_key"),
        "oidc_provider": ("issuer_url",),
    }
    found: dict[str, dict[str, Any]] = {}
    for domain, fields in targets.items():
        for entry in hass.config_entries.async_entries(domain):
            merged = {**entry.data, **entry.options}
            extracted = {
                f: merged.get(f) for f in fields if merged.get(f) not in (None, "")
            }
            if extracted:
                found[domain] = extracted
                break
    return found


async def async_ensure_application_credentials(
    hass: Any,
    domain: str,
    client_id: str,
    client_secret: str,
    name: str = "",
) -> bool:
    """Import OAuth2 client credentials into HA Application Credentials when available."""
    if hass is None or not client_id or not client_secret:
        return False
    try:
        from homeassistant.components.application_credentials import (
            ClientCredential,
            async_import_client_credential,
        )

        await async_import_client_credential(
            hass,
            domain,
            ClientCredential(client_id, client_secret, name=name or domain),
        )
        return True
    except (ImportError, AttributeError, ValueError):
        return False
