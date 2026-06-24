"""Tests for V4 Browser-Use endpoints."""
import pytest
from fastapi.testclient import TestClient
from unittest.mock import patch, AsyncMock

from app.main import app


@pytest.fixture
def client():
    return TestClient(app)


class TestBrowserStatus:
    """Tests for GET /api/v4/browser/status."""

    def test_status_returns_browser_info(self, client):
        """Should return browser-use service status."""
        res = client.get("/api/v4/browser/status")
        assert res.status_code == 200
        data = res.json()
        assert "enabled" in data
        assert "ready" in data


class TestBrowserSearch:
    """Tests for POST /api/v4/browser/search."""

    def test_search_returns_results(self, client):
        """Should return search results."""
        with patch("app.api.v4_browser.browser_service") as mock_svc:
            mock_result = AsyncMock()
            mock_result.query = "STM32F4"
            mock_result.results = [{"part_number": "STM32F405RGT6", "description": "ARM Cortex-M4 MCU"}]
            mock_result.total_found = 1
            mock_result.source = "octopart"
            mock_result.error = None
            mock_svc.search_component = AsyncMock(return_value=mock_result)

            res = client.post("/api/v4/browser/search", json={
                "query": "STM32F4",
                "supplier": "octopart",
            })
        assert res.status_code == 200
        data = res.json()
        assert data["success"] is True
        assert "results" in data

    def test_search_missing_query(self, client):
        """Should return 422 when query is missing."""
        res = client.post("/api/v4/browser/search", json={})
        assert res.status_code == 422


class TestBrowserDatasheet:
    """Tests for POST /api/v4/browser/datasheet."""

    def test_datasheet_returns_info(self, client):
        """Should return datasheet information."""
        with patch("app.api.v4_browser.browser_service") as mock_svc:
            mock_result = AsyncMock()
            mock_result.part_number = "STM32F405RGT6"
            mock_result.manufacturer = "STMicroelectronics"
            mock_result.description = "ARM Cortex-M4 MCU"
            mock_result.datasheet_url = "https://example.com/ds.pdf"
            mock_result.key_specs = {"flash": "1MB", "ram": "192KB"}
            mock_result.pinout = {}
            mock_result.features = []
            mock_result.applications = []
            mock_result.package_options = []
            mock_result.raw_summary = "Summary"
            mock_result.error = None
            mock_svc.get_datasheet = AsyncMock(return_value=mock_result)

            res = client.post("/api/v4/browser/datasheet", json={
                "part_number": "STM32F405RGT6",
            })
        assert res.status_code == 200
        data = res.json()
        assert data["success"] is True

    def test_datasheet_missing_part_number(self, client):
        """Should return 422 when part_number is missing."""
        res = client.post("/api/v4/browser/datasheet", json={})
        assert res.status_code == 422


class TestBrowserPrice:
    """Tests for POST /api/v4/browser/price."""

    def test_price_returns_comparison(self, client):
        """Should return price comparison."""
        with patch("app.api.v4_browser.browser_service") as mock_svc:
            mock_price = AsyncMock()
            mock_price.supplier = "DigiKey"
            mock_price.part_number = "STM32F405RGT6"
            mock_price.description = "MCU"
            mock_price.price_usd = 12.50
            mock_price.stock = 1000
            mock_price.moq = 1
            mock_price.datasheet_url = ""
            mock_svc.compare_prices = AsyncMock(return_value=[mock_price])

            res = client.post("/api/v4/browser/price", json={
                "part_number": "STM32F405RGT6",
            })
        assert res.status_code == 200
        data = res.json()
        assert data["success"] is True
        assert "prices" in data

    def test_price_missing_part_number(self, client):
        """Should return 422 when part_number is missing."""
        res = client.post("/api/v4/browser/price", json={})
        assert res.status_code == 422


class TestBrowserStock:
    """Tests for POST /api/v4/browser/stock."""

    def test_stock_returns_availability(self, client):
        """Should return stock availability."""
        with patch("app.api.v4_browser.browser_service") as mock_svc:
            mock_svc.check_stock = AsyncMock(return_value={
                "DigiKey": {"stock": 1000, "moq": 1},
                "Mouser": {"stock": 500, "moq": 1},
            })

            res = client.post("/api/v4/browser/stock", json={
                "part_number": "STM32F405RGT6",
            })
        assert res.status_code == 200
        data = res.json()
        assert data["success"] is True
        assert "stock" in data

    def test_stock_missing_part_number(self, client):
        """Should return 422 when part_number is missing."""
        res = client.post("/api/v4/browser/stock", json={})
        assert res.status_code == 422


class TestBrowserRefDesigns:
    """Tests for POST /api/v4/browser/ref-designs."""

    def test_ref_designs_returns_results(self, client):
        """Should return reference designs."""
        with patch("app.api.v4_browser.browser_service") as mock_svc:
            mock_svc.find_reference_designs = AsyncMock(return_value=[
                {"title": "STM32F4 Discovery Board", "url": "https://example.com"},
            ])

            res = client.post("/api/v4/browser/ref-designs", json={
                "part_number": "STM32F405RGT6",
            })
        assert res.status_code == 200
        data = res.json()
        assert data["success"] is True
        assert "reference_designs" in data

    def test_ref_designs_missing_part_number(self, client):
        """Should return 422 when part_number is missing."""
        res = client.post("/api/v4/browser/ref-designs", json={})
        assert res.status_code == 422


class TestBrowserOptimizeBOM:
    """Tests for POST /api/v4/browser/optimize-bom."""

    def test_optimize_bom_returns_result(self, client):
        """Should return BOM optimization results."""
        with patch("app.api.v4_browser.browser_service") as mock_svc:
            mock_svc.optimize_bom_cost = AsyncMock(return_value={
                "original_cost": 50.0,
                "optimized_cost": 40.0,
                "savings": 10.0,
            })

            res = client.post("/api/v4/browser/optimize-bom", json={
                "bom": [{"part_number": "STM32F405RGT6", "quantity": 1}],
            })
        assert res.status_code == 200
        data = res.json()
        assert data["success"] is True

    def test_optimize_bom_missing_bom(self, client):
        """Should return 422 when bom is missing."""
        res = client.post("/api/v4/browser/optimize-bom", json={})
        assert res.status_code == 422


class TestBrowserErrorHandling:
    """Tests for error handling in browser-use endpoints."""

    def test_search_service_error_returns_500(self, client):
        """Should return 500 when browser service raises exception."""
        with patch("app.api.v4_browser.browser_service") as mock_svc:
            mock_svc.search_component = AsyncMock(side_effect=Exception("Connection timeout"))
            res = client.post("/api/v4/browser/search", json={
                "query": "STM32F4",
                "supplier": "octopart",
            })
        assert res.status_code == 500
        assert "Search error" in res.json()["detail"]

    def test_datasheet_service_error_returns_500(self, client):
        """Should return 500 when browser service raises exception."""
        with patch("app.api.v4_browser.browser_service") as mock_svc:
            mock_svc.get_datasheet = AsyncMock(side_effect=Exception("Page not found"))
            res = client.post("/api/v4/browser/datasheet", json={
                "part_number": "STM32F405RGT6",
            })
        assert res.status_code == 500
        assert "Datasheet error" in res.json()["detail"]

    def test_price_service_error_returns_500(self, client):
        """Should return 500 when browser service raises exception."""
        with patch("app.api.v4_browser.browser_service") as mock_svc:
            mock_svc.compare_prices = AsyncMock(side_effect=Exception("Rate limited"))
            res = client.post("/api/v4/browser/price", json={
                "part_number": "STM32F405RGT6",
            })
        assert res.status_code == 500
        assert "Price comparison error" in res.json()["detail"]

    def test_stock_service_error_returns_500(self, client):
        """Should return 500 when browser service raises exception."""
        with patch("app.api.v4_browser.browser_service") as mock_svc:
            mock_svc.check_stock = AsyncMock(side_effect=Exception("Timeout"))
            res = client.post("/api/v4/browser/stock", json={
                "part_number": "STM32F405RGT6",
            })
        assert res.status_code == 500
        assert "Stock check error" in res.json()["detail"]

    def test_ref_designs_service_error_returns_500(self, client):
        """Should return 500 when browser service raises exception."""
        with patch("app.api.v4_browser.browser_service") as mock_svc:
            mock_svc.find_reference_designs = AsyncMock(side_effect=Exception("Network error"))
            res = client.post("/api/v4/browser/ref-designs", json={
                "part_number": "STM32F405RGT6",
            })
        assert res.status_code == 500
        assert "Reference design error" in res.json()["detail"]

    def test_optimize_bom_service_error_returns_500(self, client):
        """Should return 500 when browser service raises exception."""
        with patch("app.api.v4_browser.browser_service") as mock_svc:
            mock_svc.optimize_bom_cost = AsyncMock(side_effect=Exception("Calculation error"))
            res = client.post("/api/v4/browser/optimize-bom", json={
                "bom": [{"part_number": "STM32F405RGT6", "quantity": 1}],
            })
        assert res.status_code == 500
        assert "BOM optimization error" in res.json()["detail"]
