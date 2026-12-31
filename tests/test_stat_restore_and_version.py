"""Regression tests for #196 lifetime counter persistence and #192 tag monotonicity."""

from __future__ import annotations

import asyncio
import json
import os
import re
import subprocess
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

REPO_ROOT = Path(__file__).resolve().parent.parent
MANIFEST_PATH = REPO_ROOT / "custom_components" / "whatsapp" / "manifest.json"
SEMVER_RE = re.compile(r"^v?(\d+)\.(\d+)\.(\d+)(?:-(?:dev|alpha|beta|rc)\.?\d+)?$")


def _parse_release_tuple(tag: str) -> tuple[int, int, int] | None:
    m = SEMVER_RE.match(tag.strip())
    if not m:
        return None
    if any(p in tag for p in ("-dev", "-alpha", "-beta", "-rc", "a", "b")):
        return None
    return (int(m.group(1)), int(m.group(2)), int(m.group(3)))


def test_manifest_version_is_valid_semver() -> None:
    manifest = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
    version = str(manifest.get("version", ""))
    assert SEMVER_RE.match(version), f"Invalid manifest version: {version!r}"


def test_release_tag_is_monotonic_and_matches_manifest() -> None:
    ref_name = os.environ.get("GITHUB_REF_NAME", "")
    if os.environ.get("GITHUB_REF_TYPE") != "tag" or not ref_name.startswith("v"):
        return
    manifest = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
    expected = ref_name.removeprefix("v")
    assert manifest.get("version") == expected

    current = _parse_release_tuple(ref_name)
    if current is None:
        return
    tags_raw = subprocess.check_output(
        ["git", "-C", str(REPO_ROOT), "tag", "--list", "v*"], text=True
    )
    existing = [
        t
        for line in tags_raw.splitlines()
        if (t := _parse_release_tuple(line)) is not None
    ]
    if existing:
        assert current >= max(existing), (
            f"Tag {ref_name} regresses below {max(existing)}"
        )


def test_stat_sensor_preserves_lifetime_high_water_during_outage() -> None:
    from custom_components.whatsapp.sensor import WhatsAppStatSensor

    coordinator = MagicMock()
    coordinator.data = {"stats": {"sent": 5, "lifetime_sent": 1000}}
    coordinator.client.get_device_info.return_value = {}
    entry = MagicMock(entry_id="entry_1")

    sensor = WhatsAppStatSensor(coordinator, entry, "sent")
    assert sensor.native_value == 1000

    # Gateway temporarily unavailable / restarted and omits lifetime_sent
    coordinator.data = {"stats": {"sent": 3}}
    assert sensor.native_value == 1000
    assert sensor.extra_state_attributes["session_count"] == 3

    # Lower lifetime reported transiently must not decrease high-water mark
    coordinator.data = {"stats": {"sent": 4, "lifetime_sent": 400}}
    assert sensor.native_value == 1000

    # Higher lifetime advances high-water mark
    coordinator.data = {"stats": {"sent": 6, "lifetime_sent": 1005}}
    assert sensor.native_value == 1005


def test_stat_sensor_restores_persisted_value_on_startup() -> None:
    from custom_components.whatsapp.sensor import WhatsAppStatSensor

    coordinator = MagicMock()
    coordinator.data = {"stats": {"received": 2}}
    coordinator.client.get_device_info.return_value = {}
    entry = MagicMock(entry_id="entry_2")

    sensor = WhatsAppStatSensor(coordinator, entry, "received")
    with (
        patch.object(
            sensor,
            "async_get_last_sensor_data",
            AsyncMock(return_value=SimpleNamespace(native_value="4200")),
        ),
        patch(
            "homeassistant.helpers.update_coordinator.CoordinatorEntity.async_added_to_hass",
            AsyncMock(),
        ),
    ):
        asyncio.run(sensor.async_added_to_hass())

    assert sensor.native_value == 4200
    assert sensor.extra_state_attributes["session_count"] == 2
