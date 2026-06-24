"""Tests for Component Search Engine (local database fallback)."""
import pytest
from app.services.component_search import ComponentSearchEngine, CATALOG


class TestComponentSearch:
    """Tests for ComponentSearchEngine.search."""

    def test_exact_part_number_match(self):
        """Exact part number match should return highest score."""
        results = ComponentSearchEngine.search("STM32F405RGT6")
        assert len(results) > 0
        assert results[0]["part"] == "STM32F405RGT6"
        assert results[0]["relevance_score"] == 100

    def test_case_insensitive_exact_match(self):
        """Search should be case-insensitive."""
        results = ComponentSearchEngine.search("stm32f405rgt6")
        assert len(results) > 0
        assert results[0]["part"] == "STM32F405RGT6"

    def test_partial_part_number_match(self):
        """Partial part number match should return results."""
        results = ComponentSearchEngine.search("STM32")
        assert len(results) > 0
        assert all("STM32" in r["part"] for r in results)

    def test_description_keyword_match(self):
        """Keyword search in description should return results."""
        results = ComponentSearchEngine.search("Cortex-M4")
        assert len(results) > 0
        assert any("Cortex-M4" in r["desc"] for r in results)

    def test_search_with_category_filter(self):
        """Search should filter by category when provided."""
        results = ComponentSearchEngine.search("STM32", category="mcu")
        assert len(results) > 0
        assert all(r["category"] == "mcu" for r in results)

    def test_search_no_results(self):
        """Non-matching query should return empty list."""
        results = ComponentSearchEngine.search("XYZNONEXISTENT")
        assert results == []

    def test_search_invalid_category(self):
        """Invalid category should return empty list."""
        results = ComponentSearchEngine.search("STM32", category="nonexistent")
        assert results == []

    def test_results_limited_to_ten(self):
        """Results should be capped at 10 entries."""
        # Search for something broad that matches many
        results = ComponentSearchEngine.search("")
        assert len(results) <= 10

    def test_results_sorted_by_relevance(self):
        """Results should be sorted by relevance score descending."""
        results = ComponentSearchEngine.search("ARM")
        if len(results) > 1:
            for i in range(len(results) - 1):
                assert results[i]["relevance_score"] >= results[i + 1]["relevance_score"]

    def test_multi_keyword_search(self):
        """Multi-keyword search should match parts containing any keyword."""
        results = ComponentSearchEngine.search("WiFi BLE")
        assert len(results) > 0
        # ESP32-S3 should match both WiFi and BLE keywords
        part_numbers = [r["part"] for r in results]
        assert "ESP32-S3-WROOM-1-N16R8" in part_numbers

    def test_result_contains_relevance_score(self):
        """Each result should have a relevance_score field."""
        results = ComponentSearchEngine.search("STM32")
        assert all("relevance_score" in r for r in results)
        assert all(r["relevance_score"] > 0 for r in results)

    def test_result_fields_match_catalog(self):
        """Result fields should include all catalog fields plus relevance_score."""
        results = ComponentSearchEngine.search("RP2040")
        assert len(results) > 0
        result = results[0]
        assert "part" in result
        assert "desc" in result
        assert "price" in result
        assert "package" in result
        assert "category" in result
        assert "relevance_score" in result

    def test_empty_query_returns_empty(self):
        """Empty query string should return empty results."""
        results = ComponentSearchEngine.search("")
        assert results == []


class TestCatalogIntegrity:
    """Tests for the CATALOG data structure."""

    def test_catalog_has_expected_categories(self):
        """Catalog should have all expected categories."""
        expected = {"mcu", "sensor", "regulator", "connector", "radio"}
        assert expected.issubset(set(CATALOG.keys()))

    def test_catalog_entries_have_required_fields(self):
        """Each catalog entry should have required fields."""
        required_fields = {"part", "desc", "price", "package", "category"}
        for category, entries in CATALOG.items():
            for entry in entries:
                assert required_fields.issubset(entry.keys()), f"Missing fields in {category}: {entry}"

    def test_catalog_prices_are_positive(self):
        """All component prices should be positive."""
        for category, entries in CATALOG.items():
            for entry in entries:
                assert entry["price"] > 0, f"Non-positive price for {entry['part']}"

    def test_catalog_part_numbers_are_unique(self):
        """Part numbers should be unique within the catalog."""
        all_parts = []
        for entries in CATALOG.values():
            for entry in entries:
                all_parts.append(entry["part"])
        assert len(all_parts) == len(set(all_parts)), "Duplicate part numbers found"
