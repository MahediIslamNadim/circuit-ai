"""Tests for the AI-powered component fetcher service."""
import json
import asyncio
import os
from unittest.mock import patch, AsyncMock, MagicMock

import pytest


@pytest.fixture
def temp_db(tmp_path, monkeypatch):
    """Point the db singleton at a fresh temp database and init the schema."""
    import db as db_pkg

    db_pkg._conn = None
    monkeypatch.setattr(db_pkg, "DB_PATH", str(tmp_path / "test.db"))
    db_pkg.init_db()
    yield db_pkg
    db_pkg._conn = None


def _ai_response(payload: dict):
    resp = MagicMock()
    resp.choices = [MagicMock()]
    resp.choices[0].message.content = json.dumps(payload)
    return resp


def test_offline_fallback_known_part(temp_db):
    """Without an API key, a known part resolves via offline lookup tables."""
    from app.services import component_fetcher as cf

    with patch.dict(os.environ, {"OPENAI_API_KEY": ""}, clear=False):
        result = asyncio.run(cf.fetch_component("NE555P"))

    assert result["source"] == "offline"
    assert result["part_number"] == "NE555P"
    assert "555" in result["description"] or result["found"]


def test_offline_resolves_friendly_term(temp_db):
    """A friendly term like '10k' maps to a canonical part offline."""
    from app.services import component_fetcher as cf

    with patch.dict(os.environ, {"OPENAI_API_KEY": ""}, clear=False):
        result = asyncio.run(cf.fetch_component("10k"))

    assert result["part_number"] == "RC0603FR-0710KL"


def test_ai_path_caches_to_db(temp_db):
    """A successful AI fetch is normalized, returned, and written to the DB."""
    from app.services import component_fetcher as cf

    payload = {
        "found": True,
        "part_number": "ATSAMD21G18",
        "manufacturer": "Microchip",
        "category": "mcu",
        "package": "TQFP-48",
        "footprint": "TQFP-48",
        "voltage_min": 1.62,
        "voltage_max": 3.63,
        "current_max_mA": 90.0,
        "datasheet_url": "https://example.com/ds.pdf",
        "description": "ARM Cortex-M0+ MCU, 48MHz",
        "specs": {"core": "Cortex-M0+", "flash": "256KB"},
        "pinout": [{"pin": "1", "name": "VDD", "type": "power"}],
        "alternatives": ["ATSAMD21G17"],
        "estimated_price_usd": 3.2,
    }
    mock_client = MagicMock()
    mock_client.chat.completions.create = AsyncMock(return_value=_ai_response(payload))

    with patch.dict(os.environ, {"OPENAI_API_KEY": "test-key"}, clear=False), \
         patch("app.services.ai_service.client", mock_client):
        result = asyncio.run(cf.fetch_component("ATSAMD21G18"))

    assert result["source"] == "ai"
    assert result["current_max"] == 90.0
    assert result["price"] == 3.2
    assert result["specs"]["pinout"][0]["name"] == "VDD"

    # Second call (no force) must hit the cache, not the AI client again.
    mock_client.chat.completions.create.reset_mock()
    with patch("app.services.ai_service.client", mock_client):
        cached = asyncio.run(cf.fetch_component("ATSAMD21G18"))
    assert cached["source"] == "cache"
    mock_client.chat.completions.create.assert_not_called()


def test_blank_part_number_raises(temp_db):
    from app.services import component_fetcher as cf

    with pytest.raises(ValueError):
        asyncio.run(cf.fetch_component("   "))
