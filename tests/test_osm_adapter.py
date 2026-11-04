"""Tests for the OpenStreetMap adapter and radar OSM source (no network)."""

import json
import os
import tempfile
import unittest
from unittest import mock

from core import osm_adapter


class FakeResponse:
    def __init__(self, status_code=200, payload=None):
        self.status_code = status_code
        self._payload = payload if payload is not None else {}

    def json(self):
        return self._payload


NOMINATIM_OK = [{"lat": "-26.13", "lon": "28.59",
                 "display_name": "Daveyton, Ekurhuleni, Gauteng"}]

OVERPASS_OK = {"elements": [
    {"type": "node", "id": 1,
     "tags": {"name": "Daveyton Panel Beaters", "shop": "car_repair",
             "addr:street": "Main Rd", "addr:suburb": "Daveyton",
             "phone": "+27 11 555 0192"}},
    {"type": "way", "id": 2,
     "tags": {"name": "Kasi Shisanyama", "amenity": "restaurant",
             "addr:city": "Daveyton"}},
    {"type": "node", "id": 3, "tags": {"shop": "car_repair"}},  # unnamed: skip
]}


class TestOsmAdapter(unittest.TestCase):
    def test_blank_location_rejected(self):
        report = osm_adapter.search_nearby("  ")
        self.assertFalse(report["available"])

    def test_no_requests_degrades(self):
        with mock.patch.object(osm_adapter, "requests", None):
            report = osm_adapter.search_nearby("Daveyton")
        self.assertFalse(report["available"])

    def test_geocode_miss_reports_cleanly(self):
        with mock.patch("core.osm_adapter.requests") as req:
            req.get.return_value = FakeResponse(200, [])
            report = osm_adapter.search_nearby("Nowhere XX")
        self.assertFalse(report["available"])
        self.assertIn("Could not locate", report["error"])

    def test_overpass_maps_and_filters(self):
        with tempfile.TemporaryDirectory() as tmp:
            cache = os.path.join(tmp, "cache.json")
            with mock.patch.object(osm_adapter, "OSM_CACHE_FILE", cache):
                with mock.patch("core.osm_adapter.requests") as req:
                    req.get.return_value = FakeResponse(200, NOMINATIM_OK)
                    req.post.return_value = FakeResponse(200, OVERPASS_OK)
                    report = osm_adapter.search_nearby(
                        "Daveyton", "Automotive Repair", 15)
        self.assertTrue(report["available"])
        # Restaurant + unnamed node filtered out for this category.
        self.assertEqual(len(report["leads"]), 1)
        lead = report["leads"][0]
        self.assertEqual(lead["name"], "Daveyton Panel Beaters")
        self.assertEqual(lead["phone"], "+27 11 555 0192")
        self.assertEqual(lead["source"], "osm")
        self.assertIn("Main Rd", lead["location"])

    def test_all_category_accepts_named(self):
        with tempfile.TemporaryDirectory() as tmp:
            cache = os.path.join(tmp, "cache.json")
            with mock.patch.object(osm_adapter, "OSM_CACHE_FILE", cache):
                with mock.patch("core.osm_adapter.requests") as req:
                    req.get.return_value = FakeResponse(200, NOMINATIM_OK)
                    req.post.return_value = FakeResponse(200, OVERPASS_OK)
                    report = osm_adapter.search_nearby("Daveyton", "All", 15)
        self.assertEqual(len(report["leads"]), 2)

    def test_overpass_error_surfaced(self):
        with tempfile.TemporaryDirectory() as tmp:
            cache = os.path.join(tmp, "cache.json")
            with mock.patch.object(osm_adapter, "OSM_CACHE_FILE", cache):
                with mock.patch("core.osm_adapter.requests") as req:
                    req.get.return_value = FakeResponse(200, NOMINATIM_OK)
                    req.post.return_value = FakeResponse(429, {})
                    report = osm_adapter.search_nearby("Daveyton")
        self.assertFalse(report["available"])
        self.assertIn("429", report["error"])

    def test_timeout_error_is_friendly(self):
        with tempfile.TemporaryDirectory() as tmp:
            cache = os.path.join(tmp, "cache.json")
            with mock.patch.object(osm_adapter, "OSM_CACHE_FILE", cache):
                with mock.patch("core.osm_adapter.requests") as req:
                    req.get.return_value = FakeResponse(200, NOMINATIM_OK)
                    req.post.side_effect = Exception("Read timed out.")
                    report = osm_adapter.search_nearby("Daveyton")
        self.assertFalse(report["available"])
        self.assertIn("busy", report["error"])
        self.assertNotIn("HTTPSConnectionPool", report["error"])

    def test_small_radius_retry_after_timeout(self):
        queries = []

        def fake_post(url, data=None, headers=None, timeout=None):
            queries.append(data["data"])
            if "around:3000" in data["data"]:
                return FakeResponse(200, OVERPASS_OK)
            raise Exception("Read timed out.")

        with tempfile.TemporaryDirectory() as tmp:
            cache = os.path.join(tmp, "cache.json")
            with mock.patch.object(osm_adapter, "OSM_CACHE_FILE", cache):
                with mock.patch("core.osm_adapter.requests") as req:
                    req.get.return_value = FakeResponse(200, NOMINATIM_OK)
                    req.post.side_effect = fake_post
                    report = osm_adapter.search_nearby("Daveyton", "All", 15)
        self.assertTrue(report["available"])
        self.assertTrue(any("around:3000" in q for q in queries))

    def test_mirrors_raced_not_sequential(self):
        import threading
        import time

        state = {"inflight": 0, "peak": 0}
        lock = threading.Lock()

        def fake_post(url, data=None, headers=None, timeout=None):
            with lock:
                state["inflight"] += 1
                state["peak"] = max(state["peak"], state["inflight"])
            try:
                time.sleep(0.2)
                return FakeResponse(200, OVERPASS_OK)
            finally:
                with lock:
                    state["inflight"] -= 1

        with tempfile.TemporaryDirectory() as tmp:
            cache = os.path.join(tmp, "cache.json")
            with mock.patch.object(osm_adapter, "OSM_CACHE_FILE", cache):
                with mock.patch("core.osm_adapter.requests") as req:
                    req.get.return_value = FakeResponse(200, NOMINATIM_OK)
                    req.post.side_effect = fake_post
                    report = osm_adapter.search_nearby("Daveyton", "All", 15)
        self.assertTrue(report["available"])
        # Mirror requests overlap in flight; sequential code peaks at 1.
        self.assertGreater(state["peak"], 1)

    def test_cache_serves_when_overpass_down(self):
        with tempfile.TemporaryDirectory() as tmp:
            cache = os.path.join(tmp, "cache.json")
            key = osm_adapter._cache_key("Daveyton", "All", 15)
            with open(cache, "w", encoding="utf-8") as f:
                import time

                json.dump({key: {"saved_at": time.time(),
                                 "center": {"label": "Daveyton"},
                                 "leads": [{"name": "Cached Shop"}]}}, f)
            with mock.patch.object(osm_adapter, "OSM_CACHE_FILE", cache):
                with mock.patch("core.osm_adapter.requests") as req:
                    req.get.return_value = FakeResponse(200, NOMINATIM_OK)
                    req.post.side_effect = Exception("Read timed out.")
                    report = osm_adapter.search_nearby("Daveyton", "All", 15)
        self.assertTrue(report["available"])
        self.assertTrue(report["cached"])
        self.assertEqual(report["leads"][0]["name"], "Cached Shop")


class TestRadarOsm(unittest.TestCase):
    def test_osm_source_live_path(self):
        import server

        live = {"available": True, "error": "",
                "center": {"lat": -26.1, "lng": 28.5, "label": "Daveyton"},
                "leads": [{"name": "OSM Only Shop", "category": "Services",
                           "location": "Daveyton", "has_website": False,
                           "website_url": None, "phone": "+27 82 555 0100",
                           "source": "osm"}]}
        with mock.patch("core.osm_adapter.search_nearby", return_value=live):
            ok, payload, status = server.validate_radar(
                {"location": "Daveyton", "source": "osm"})
        self.assertTrue(ok)
        self.assertEqual(status, 200)
        self.assertEqual(payload["osm"]["count"], 1)
        self.assertIn("OSM Only Shop", [l["name"] for l in payload["leads"]])

    def test_all_merges_store_and_osm(self):
        import server

        o = {"available": True, "error": "", "center": None,
             "leads": [{"name": "OSM Only", "category": "Services",
                        "location": "Daveyton", "has_website": False,
                        "website_url": None, "phone": "+27 82 555 0100",
                        "source": "osm"}]}
        with mock.patch("core.osm_adapter.search_nearby", return_value=o):
            ok, payload, _ = server.validate_radar(
                {"location": "Daveyton", "source": "all"})
        names = [l["name"] for l in payload["leads"]]
        self.assertIn("OSM Only", names)
        self.assertGreater(payload["matched"], 1)  # plus store leads
        self.assertEqual(payload["source"], "all")

    def test_unreachable_leads_hidden(self):
        import server

        o = {"available": True, "error": "", "center": None,
             "leads": [{"name": "Ghost Shop", "category": "Services",
                        "location": "Daveyton", "has_website": False,
                        "website_url": None, "phone": "", "source": "osm"}]}
        with mock.patch("core.osm_adapter.search_nearby", return_value=o):
            ok, payload, _ = server.validate_radar(
                {"location": "", "source": "osm"})
        self.assertTrue(ok)
        self.assertNotIn("Ghost Shop", [l["name"] for l in payload["leads"]])
        self.assertGreaterEqual(payload["hidden_unreachable"], 1)


if __name__ == "__main__":
    unittest.main()
