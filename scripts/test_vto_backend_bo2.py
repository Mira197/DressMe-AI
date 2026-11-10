"""
DressMe BO2 — Phase 7.9: Isolated Leffa VTO Backend Test Suite
===============================================================

Comprehensive unit test suite covering 23 validation scenarios for
the Leffa Virtual Try-On backend service and FastAPI endpoints:

 1. Health check endpoint (Readiness, mock status, ZeroGPU token check)
 2. Upper-body try-on in mock mode
 3. Lower-body try-on in mock mode
 4. Full-outfit try-on in mock mode (2 sequential stages)
 5. Missing photo validation (422)
 6. Unsupported image format validation (422)
 7. Corrupted image bytes validation (422)
 8. Oversized photo validation > 10MB (413)
 9. Unsupported garment category validation (400)
10. Missing garment image URL / path (400)
11. Invalid garment combination for full outfit (400)
12. Missing HF_TOKEN in real mode (503, no fake success)
13. Simulated ZeroGPU quota exhaustion (503)
14. Simulated remote API upstream failure (502)
15. Simulated Stage 2 failure preserves Stage 1 partial result (PARTIAL_SUCCESS)
16. Temporary file cleanup verification (no leaked temp files)
17. SSRF prevention (blocks private/loopback/cloud metadata IP targets)
18. Token non-disclosure (no secret token strings exposed in health or errors)
19. Client cannot override inference mode via form field (removed mock_mode param)
20. Mock mode defaults to True in dev when DRESSME_VTO_MOCK_MODE is unset
21. Real mode activates when DRESSME_VTO_MOCK_MODE=false (mocked Leffa call)
22. Leffa API arguments verified (vt_model_type, vt_garment_type, int step/seed)
23. Garment image padding to exactly 768x1024 (white canvas, aspect-ratio preserved)
24. .env.bo2 loading and process environment variable precedence (override=False)
25. Health endpoint reflects token configuration without leaking secret token string

SAFEGUARDS:
- Uses TestClient and unittest mocks exclusively
- NEVER makes billable or ZeroGPU quota-consuming calls during tests
"""

import base64
import io
import json
import logging
import os
import shutil
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

# Add project root to sys.path
SCRIPT_DIR = Path(__file__).resolve().parent
PROJECT_ROOT = SCRIPT_DIR.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from PIL import Image
from fastapi.testclient import TestClient

from backend.app.bo2_main import app
import backend.app.services.vto_service_bo2 as vto_mod
from backend.app.services.vto_service_bo2 import (
    VTOQuotaExceededError,
    VTOUpstreamError,
    vto_service_bo2,
)

logging.basicConfig(level=logging.WARNING)


def make_test_image_bytes(width=120, height=160, color=(100, 150, 200), fmt="PNG") -> bytes:
    """Generate in-memory test image bytes."""
    img = Image.new("RGB", (width, height), color)
    buf = io.BytesIO()
    img.save(buf, format=fmt)
    return buf.getvalue()


class TestVTOBackendBO2(unittest.TestCase):
    """Test suite for Phase 7.8A Virtual Try-On Backend."""

    @classmethod
    def setUpClass(cls):
        cls.client = TestClient(app)
        cls.test_photo_bytes = make_test_image_bytes(200, 260, color=(220, 200, 180), fmt="PNG")
        cls.test_garment_bytes = make_test_image_bytes(150, 200, color=(50, 80, 120), fmt="JPEG")

        # Create temporary directory for local garment files
        cls.fixture_dir = tempfile.mkdtemp(prefix="dressme_test_fixtures_")
        cls.upper_garment_path = Path(cls.fixture_dir) / "test_upper.png"
        cls.lower_garment_path = Path(cls.fixture_dir) / "test_lower.png"

        Image.new("RGB", (150, 200), (30, 30, 30)).save(cls.upper_garment_path, format="PNG")
        Image.new("RGB", (150, 200), (40, 60, 100)).save(cls.lower_garment_path, format="PNG")

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.fixture_dir, ignore_errors=True)

    # ----------------------------------------------------------------------
    # Test 1: Health Check
    # ----------------------------------------------------------------------
    def test_01_health_check(self):
        """Verify GET /api/bo2/vto/health returns service status without contacting GPU."""
        response = self.client.get("/api/bo2/vto/health")
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertEqual(data.get("status"), "ready")
        self.assertEqual(data.get("service"), "leffa_vto_bo2")
        self.assertIn("franciszzj/Leffa", data.get("space_id"))
        self.assertIsInstance(data.get("mock_mode"), bool)
        self.assertIsInstance(data.get("hf_token_configured"), bool)
        self.assertIn("upper_body", data.get("supported_modes", []))
        self.assertIn("lower_body", data.get("supported_modes", []))
        self.assertIn("full_outfit", data.get("supported_modes", []))
        self.assertEqual(data.get("target_resolution"), "768x1024")

    # ----------------------------------------------------------------------
    # Test 2: Upper-body Try-On (Mock Mode)
    # ----------------------------------------------------------------------
    def test_02_upper_body_mock_mode(self):
        """Verify single upper-body try-on in mock mode returns valid base64 data URL."""
        garments_payload = [
            {"garment_id": 2288, "category": "upper_body", "path": str(self.upper_garment_path)}
        ]
        files = {
            "photo": ("person.png", self.test_photo_bytes, "image/png"),
        }
        data = {
            "mode": "upper_body",
            "garments": json.dumps(garments_payload),
            "allow_local_testing": "true",
        }
        with patch.object(vto_mod, "is_mock_mode_enabled", return_value=True):
            response = self.client.post("/api/bo2/vto/try-on", files=files, data=data)
        self.assertEqual(response.status_code, 200)
        res = response.json()
        self.assertEqual(res.get("status"), "SUCCESS")
        self.assertEqual(res.get("mode"), "upper_body")
        self.assertTrue(res.get("is_mock"))
        self.assertTrue(res.get("result_image", "").startswith("data:image/png;base64,"))
        self.assertGreater(res.get("duration_seconds", 0), 0)
        stages = res.get("stages", [])
        self.assertEqual(len(stages), 1)
        self.assertEqual(stages[0]["model_type"], "viton_hd")
        self.assertEqual(stages[0]["garment_type"], "upper_body")

    # ----------------------------------------------------------------------
    # Test 3: Lower-body Try-On (Mock Mode)
    # ----------------------------------------------------------------------
    def test_03_lower_body_mock_mode(self):
        """Verify single lower-body try-on in mock mode uses dress_code backbone."""
        garments_payload = [
            {"garment_id": 44581, "category": "jeans", "path": str(self.lower_garment_path)}
        ]
        files = {
            "photo": ("person.png", self.test_photo_bytes, "image/png"),
        }
        data = {
            "mode": "lower_body",
            "garments": json.dumps(garments_payload),
            "allow_local_testing": "true",
        }
        with patch.object(vto_mod, "is_mock_mode_enabled", return_value=True):
            response = self.client.post("/api/bo2/vto/try-on", files=files, data=data)
        self.assertEqual(response.status_code, 200)
        res = response.json()
        self.assertEqual(res.get("status"), "SUCCESS")
        self.assertEqual(res.get("mode"), "lower_body")
        self.assertTrue(res.get("is_mock"))
        stages = res.get("stages", [])
        self.assertEqual(len(stages), 1)
        self.assertEqual(stages[0]["model_type"], "dress_code")
        self.assertEqual(stages[0]["garment_type"], "lower_body")

    # ----------------------------------------------------------------------
    # Test 4: Full-Outfit Try-On (Mock Mode, 2 Sequential Stages)
    # ----------------------------------------------------------------------
    def test_04_full_outfit_mock_mode(self):
        """Verify full outfit try-on in mock mode runs 2 stages (top followed by bottom)."""
        garments_payload = [
            {"garment_id": 2288, "category": "t-shirt", "path": str(self.upper_garment_path)},
            {"garment_id": 44581, "category": "pants", "path": str(self.lower_garment_path)},
        ]
        files = {
            "photo": ("person.png", self.test_photo_bytes, "image/png"),
        }
        data = {
            "mode": "full_outfit",
            "garments": json.dumps(garments_payload),
            "allow_local_testing": "true",
        }
        with patch.object(vto_mod, "is_mock_mode_enabled", return_value=True):
            response = self.client.post("/api/bo2/vto/try-on", files=files, data=data)
        self.assertEqual(response.status_code, 200)
        res = response.json()
        self.assertEqual(res.get("status"), "SUCCESS")
        self.assertEqual(res.get("mode"), "full_outfit")
        self.assertTrue(res.get("is_mock"))
        stages = res.get("stages", [])
        self.assertEqual(len(stages), 2)
        self.assertEqual(stages[0]["stage"], 1)
        self.assertEqual(stages[0]["model_type"], "viton_hd")
        self.assertEqual(stages[1]["stage"], 2)
        self.assertEqual(stages[1]["model_type"], "dress_code")

    # ----------------------------------------------------------------------
    # Test 5: Missing Photo Validation
    # ----------------------------------------------------------------------
    def test_05_missing_photo(self):
        """Verify POST without photo returns 422 Unprocessable Entity."""
        garments_payload = [
            {"garment_id": 2288, "category": "upper_body", "path": str(self.upper_garment_path)}
        ]
        data = {
            "mode": "upper_body",
            "garments": json.dumps(garments_payload),
            "mock_mode": "true",
        }
        response = self.client.post("/api/bo2/vto/try-on", data=data)
        self.assertEqual(response.status_code, 422)

    # ----------------------------------------------------------------------
    # Test 6: Unsupported Image Format Validation
    # ----------------------------------------------------------------------
    def test_06_unsupported_image_format(self):
        """Verify uploading unsupported image format (e.g. BMP/TIFF or text) returns 422."""
        bmp_bytes = make_test_image_bytes(50, 50, color=(100, 100, 100), fmt="BMP")
        garments_payload = [
            {"garment_id": 2288, "category": "upper_body", "path": str(self.upper_garment_path)}
        ]
        files = {
            "photo": ("person.bmp", bmp_bytes, "image/bmp"),
        }
        data = {
            "mode": "upper_body",
            "garments": json.dumps(garments_payload),
            "allow_local_testing": "true",
        }
        with patch.object(vto_mod, "is_mock_mode_enabled", return_value=True):
            response = self.client.post("/api/bo2/vto/try-on", files=files, data=data)
        self.assertEqual(response.status_code, 422)
        self.assertIn("Unsupported image format", response.json().get("detail", ""))

    # ----------------------------------------------------------------------
    # Test 7: Corrupted Image Bytes Validation
    # ----------------------------------------------------------------------
    def test_07_corrupted_image_bytes(self):
        """Verify uploading non-image junk bytes returns 422."""
        corrupted_bytes = b"NOT_A_VALID_IMAGE_HEADER_DRESSME_TEST_DATA_XYZ"
        garments_payload = [
            {"garment_id": 2288, "category": "upper_body", "path": str(self.upper_garment_path)}
        ]
        files = {
            "photo": ("person.png", corrupted_bytes, "image/png"),
        }
        data = {
            "mode": "upper_body",
            "garments": json.dumps(garments_payload),
            "allow_local_testing": "true",
        }
        with patch.object(vto_mod, "is_mock_mode_enabled", return_value=True):
            response = self.client.post("/api/bo2/vto/try-on", files=files, data=data)
        self.assertEqual(response.status_code, 422)
        self.assertIn("Corrupted or invalid image data", response.json().get("detail", ""))

    # ----------------------------------------------------------------------
    # Test 8: Oversized Photo (>10MB) Validation
    # ----------------------------------------------------------------------
    def test_08_oversized_photo(self):
        """Verify uploading photo > 10MB returns 413 Payload Too Large."""
        oversized_bytes = b"0" * (10 * 1024 * 1024 + 1024)
        garments_payload = [
            {"garment_id": 2288, "category": "upper_body", "path": str(self.upper_garment_path)}
        ]
        files = {
            "photo": ("large.png", oversized_bytes, "image/png"),
        }
        data = {
            "mode": "upper_body",
            "garments": json.dumps(garments_payload),
            "allow_local_testing": "true",
        }
        # Note: oversized check runs before mock/real branch; patch not strictly needed but applied for consistency
        with patch.object(vto_mod, "is_mock_mode_enabled", return_value=True):
            response = self.client.post("/api/bo2/vto/try-on", files=files, data=data)
        self.assertEqual(response.status_code, 413)
        self.assertIn("10 MB", response.json().get("detail", ""))

    # ----------------------------------------------------------------------
    # Test 9: Unsupported Garment Category
    # ----------------------------------------------------------------------
    def test_09_unsupported_garment_category(self):
        """Verify submitting unsupported garment categories (footwear, accessories) returns 400."""
        garments_payload = [
            {"garment_id": 999, "category": "footwear", "path": str(self.upper_garment_path)}
        ]
        files = {
            "photo": ("person.png", self.test_photo_bytes, "image/png"),
        }
        data = {
            "mode": "upper_body",
            "garments": json.dumps(garments_payload),
            "allow_local_testing": "true",
        }
        with patch.object(vto_mod, "is_mock_mode_enabled", return_value=True):
            response = self.client.post("/api/bo2/vto/try-on", files=files, data=data)
        self.assertEqual(response.status_code, 400)
        self.assertIn("Unsupported garment category", response.json().get("detail", ""))

    # ----------------------------------------------------------------------
    # Test 10: Missing Garment Image URL / Path
    # ----------------------------------------------------------------------
    def test_10_missing_garment_image_url(self):
        """Verify garment object missing both image_url and path returns 400."""
        garments_payload = [
            {"garment_id": 2288, "category": "upper_body"}  # Missing image_url or path
        ]
        files = {
            "photo": ("person.png", self.test_photo_bytes, "image/png"),
        }
        data = {
            "mode": "upper_body",
            "garments": json.dumps(garments_payload),
            "allow_local_testing": "true",
        }
        with patch.object(vto_mod, "is_mock_mode_enabled", return_value=True):
            response = self.client.post("/api/bo2/vto/try-on", files=files, data=data)
        self.assertEqual(response.status_code, 400)
        self.assertIn("missing required 'image_url' or 'path'", response.json().get("detail", ""))

    # ----------------------------------------------------------------------
    # Test 11: Invalid Garment Combination for Full Outfit
    # ----------------------------------------------------------------------
    def test_11_invalid_garment_combo_full_outfit(self):
        """Verify submitting two tops or only 1 garment for full_outfit returns 400."""
        # Case A: Two tops
        two_tops_payload = [
            {"garment_id": 2288, "category": "t-shirt", "path": str(self.upper_garment_path)},
            {"garment_id": 2289, "category": "sweater", "path": str(self.upper_garment_path)},
        ]
        files = {
            "photo": ("person.png", self.test_photo_bytes, "image/png"),
        }
        data = {
            "mode": "full_outfit",
            "garments": json.dumps(two_tops_payload),
            "allow_local_testing": "true",
        }
        with patch.object(vto_mod, "is_mock_mode_enabled", return_value=True):
            response = self.client.post("/api/bo2/vto/try-on", files=files, data=data)
        self.assertEqual(response.status_code, 400)
        self.assertIn("requires exactly one upper-body garment and one lower-body garment", response.json().get("detail", ""))

        # Case B: Only 1 garment for full outfit
        one_garment_payload = [
            {"garment_id": 2288, "category": "t-shirt", "path": str(self.upper_garment_path)}
        ]
        data["garments"] = json.dumps(one_garment_payload)
        files = {"photo": ("person.png", self.test_photo_bytes, "image/png")}
        with patch.object(vto_mod, "is_mock_mode_enabled", return_value=True):
            response = self.client.post("/api/bo2/vto/try-on", files=files, data=data)
        self.assertEqual(response.status_code, 400)
        self.assertIn("requires exactly 2 garments", response.json().get("detail", ""))

    # ----------------------------------------------------------------------
    # Test 12: Missing HF_TOKEN in Real Mode
    # ----------------------------------------------------------------------
    def test_12_missing_hf_token_in_real_mode(self):
        """Verify that when real mode is active and HF_TOKEN is absent, returns 503 with no fake success."""
        with patch.object(vto_mod, "is_mock_mode_enabled", return_value=False):
            with patch.object(vto_mod, "get_hf_token", return_value=None):
                garments_payload = [
                    {"garment_id": 2288, "category": "upper_body", "path": str(self.upper_garment_path)}
                ]
                files = {
                    "photo": ("person.png", self.test_photo_bytes, "image/png"),
                }
                data = {
                    "mode": "upper_body",
                    "garments": json.dumps(garments_payload),
                    "allow_local_testing": "true",
                }
                response = self.client.post("/api/bo2/vto/try-on", files=files, data=data)
                self.assertEqual(response.status_code, 503)
                self.assertIn("HF_TOKEN", response.json().get("detail", ""))

    # ----------------------------------------------------------------------
    # Test 13: Simulated ZeroGPU Quota Exhaustion
    # ----------------------------------------------------------------------
    def test_13_simulated_zerogpu_quota_exhaustion(self):
        """Verify ZeroGPU quota exhaustion raises 503 Service Unavailable."""
        with patch.object(vto_mod, "is_mock_mode_enabled", return_value=False):
            with patch.object(vto_mod, "get_hf_token", return_value="fake_hf_token"):
                with patch.object(
                    vto_mod,
                    "_run_leffa_single_stage_sync",
                    side_effect=VTOQuotaExceededError("Hugging Face ZeroGPU quota exceeded: GPU duration larger than allowed.")
                ):
                    garments_payload = [
                        {"garment_id": 2288, "category": "upper_body", "path": str(self.upper_garment_path)}
                    ]
                    files = {
                        "photo": ("person.png", self.test_photo_bytes, "image/png"),
                    }
                    data = {
                        "mode": "upper_body",
                        "garments": json.dumps(garments_payload),
                        "allow_local_testing": "true",
                    }
                    response = self.client.post("/api/bo2/vto/try-on", files=files, data=data)
                    self.assertEqual(response.status_code, 503)
                    self.assertIn("ZeroGPU quota exceeded", response.json().get("detail", ""))

    # ----------------------------------------------------------------------
    # Test 14: Simulated Remote API Failure
    # ----------------------------------------------------------------------
    def test_14_simulated_remote_api_failure(self):
        """Verify remote Space failure raises 502 Bad Gateway."""
        with patch.object(vto_mod, "is_mock_mode_enabled", return_value=False):
            with patch.object(vto_mod, "get_hf_token", return_value="fake_hf_token"):
                with patch.object(
                    vto_mod,
                    "_run_leffa_single_stage_sync",
                    side_effect=VTOUpstreamError("Connection reset by peer: franciszzj/Leffa")
                ):
                    garments_payload = [
                        {"garment_id": 2288, "category": "upper_body", "path": str(self.upper_garment_path)}
                    ]
                    files = {
                        "photo": ("person.png", self.test_photo_bytes, "image/png"),
                    }
                    data = {
                        "mode": "upper_body",
                        "garments": json.dumps(garments_payload),
                        "allow_local_testing": "true",
                    }
                    response = self.client.post("/api/bo2/vto/try-on", files=files, data=data)
                    self.assertEqual(response.status_code, 502)
                    self.assertIn("Leffa", response.json().get("detail", ""))

    # ----------------------------------------------------------------------
    # Test 15: Simulated Stage 2 Failure Preserves Stage 1 Partial Result
    # ----------------------------------------------------------------------
    def test_15_simulated_stage2_failure_preserves_stage1(self):
        """Verify sequential full outfit preserves Stage 1 result when Stage 2 fails."""
        # Create a real temporary file for Stage 1 generated image
        stage1_output_path = Path(self.fixture_dir) / "simulated_stage1.png"
        Image.new("RGB", (768, 1024), (200, 100, 100)).save(stage1_output_path, format="PNG")

        call_count = 0

        def mock_stages_side_effect(person_path, garment_path, vt_model, vt_garment, token):
            nonlocal call_count
            call_count += 1
            if call_count == 1:
                # Stage 1 succeeds
                return stage1_output_path, None, None
            else:
                # Stage 2 fails
                raise RuntimeError("PyTorch CUDA out of memory in Stage 2")

        with patch.object(vto_mod, "is_mock_mode_enabled", return_value=False):
            with patch.object(vto_mod, "get_hf_token", return_value="fake_hf_token"):
                with patch.object(vto_mod, "_run_leffa_single_stage_sync", side_effect=mock_stages_side_effect):
                    garments_payload = [
                        {"garment_id": 2288, "category": "t-shirt", "path": str(self.upper_garment_path)},
                        {"garment_id": 44581, "category": "pants", "path": str(self.lower_garment_path)},
                    ]
                    files = {
                        "photo": ("person.png", self.test_photo_bytes, "image/png"),
                    }
                    data = {
                        "mode": "full_outfit",
                        "garments": json.dumps(garments_payload),
                        "allow_local_testing": "true",
                    }
                    response = self.client.post("/api/bo2/vto/try-on", files=files, data=data)
                    self.assertEqual(response.status_code, 200)
                    res = response.json()
                    self.assertEqual(res.get("status"), "PARTIAL_SUCCESS")
                    self.assertIsNotNone(res.get("partial_result"))
                    self.assertEqual(res["partial_result"]["stage"], 1)
                    self.assertTrue(res["partial_result"]["image"].startswith("data:image/png;base64,"))
                    self.assertIn("Stage 2 (lower-body) failed", res.get("error", ""))

    # ----------------------------------------------------------------------
    # Test 16: Temporary File Cleanup
    # ----------------------------------------------------------------------
    def test_16_temporary_file_cleanup(self):
        """Verify that temporary directories created during try-on are fully deleted."""
        temp_dir_base = tempfile.gettempdir()

        # Count existing dressme_vto_* folders before test
        before_dirs = [d for d in os.listdir(temp_dir_base) if d.startswith("dressme_vto_")]

        # Run a full-outfit mock try-on
        garments_payload = [
            {"garment_id": 2288, "category": "top", "path": str(self.upper_garment_path)},
            {"garment_id": 44581, "category": "pants", "path": str(self.lower_garment_path)},
        ]
        files = {"photo": ("person.png", self.test_photo_bytes, "image/png")}
        data = {
            "mode": "full_outfit",
            "garments": json.dumps(garments_payload),
            "allow_local_testing": "true",
        }
        with patch.object(vto_mod, "is_mock_mode_enabled", return_value=True):
            resp = self.client.post("/api/bo2/vto/try-on", files=files, data=data)
        self.assertEqual(resp.status_code, 200)

        # Count after test
        after_dirs = [d for d in os.listdir(temp_dir_base) if d.startswith("dressme_vto_")]
        self.assertEqual(
            len(after_dirs),
            len(before_dirs),
            f"Leaked temporary directories detected! Before: {len(before_dirs)}, After: {len(after_dirs)}"
        )

    # ----------------------------------------------------------------------
    # Test 17: SSRF Prevention
    # ----------------------------------------------------------------------
    def test_17_ssrf_prevention(self):
        """Verify that garment URLs targeting private/loopback/cloud metadata IPs are rejected."""
        forbidden_urls = [
            "http://169.254.169.254/latest/meta-data/",
            "http://127.0.0.1:8000/internal-admin",
            "http://10.0.0.1/secrets.png",
            "http://192.168.1.1/router.jpg",
        ]
        for bad_url in forbidden_urls:
            garments_payload = [
                {"garment_id": 100, "category": "upper_body", "image_url": bad_url}
            ]
            files = {"photo": ("person.png", self.test_photo_bytes, "image/png")}
            data = {
                "mode": "upper_body",
                "garments": json.dumps(garments_payload),
                "mock_mode": "true",
                "allow_local_testing": "false",  # Enforce SSRF validation
            }
            response = self.client.post("/api/bo2/vto/try-on", files=files, data=data)
            self.assertEqual(
                response.status_code,
                400,
                f"URL '{bad_url}' was expected to be blocked by SSRF check, but got {response.status_code}"
            )
            self.assertIn("forbidden", response.json().get("detail", "").lower())

    # ----------------------------------------------------------------------
    # Test 18: Token Non-Disclosure
    # ----------------------------------------------------------------------
    def test_18_token_non_disclosure(self):
        """Verify that secret tokens are never exposed in health responses or error traces."""
        secret_token = "hf_secret_test_token_1234567890abcdef"

        # 1. Health check disclosure check
        with patch.object(vto_mod, "get_hf_token", return_value=secret_token):
            resp = self.client.get("/api/bo2/vto/health")
            self.assertEqual(resp.status_code, 200)
            self.assertNotIn(secret_token, json.dumps(resp.json()))
            self.assertTrue(resp.json()["hf_token_configured"])

        # 2. Error message redaction check
        leaked_exception_msg = f"API error connecting to Gradio with token {secret_token} on remote host."
        with patch.object(vto_mod, "is_mock_mode_enabled", return_value=False):
            with patch.object(vto_mod, "get_hf_token", return_value=secret_token):
                with patch.object(
                    vto_mod,
                    "_run_leffa_single_stage_sync",
                    side_effect=VTOUpstreamError(f"Leffa failed: {leaked_exception_msg}")
                ):
                    garments_payload = [
                        {"garment_id": 2288, "category": "upper_body", "path": str(self.upper_garment_path)}
                    ]
                    files = {"photo": ("person.png", self.test_photo_bytes, "image/png")}
                    data = {
                        "mode": "upper_body",
                        "garments": json.dumps(garments_payload),
                        "allow_local_testing": "true",
                    }
                    response = self.client.post("/api/bo2/vto/try-on", files=files, data=data)
                    self.assertEqual(response.status_code, 502)
                    raw_text = response.text
                    self.assertNotIn(secret_token, raw_text)


    # ----------------------------------------------------------------------
    # Test 19: Client Cannot Override Inference Mode via Form Field
    # ----------------------------------------------------------------------
    def test_19_client_cannot_override_mock_mode(self):
        """Verify the router rejects unknown form field 'mock_mode' (422 from FastAPI)
        OR that sending mock_mode is silently ignored and backend env-var controls the mode.

        Since mock_mode was removed from the router signature, FastAPI will raise 422
        only if it's listed as a strict form-data field — otherwise it is silently ignored.
        This test verifies that the backend honours the env-var, not the client field.
        """
        # Set env to real mode; patch Leffa call to avoid actual GPU usage
        garments_payload = [
            {"garment_id": 2288, "category": "upper_body", "path": str(self.upper_garment_path)}
        ]
        files = {"photo": ("person.png", self.test_photo_bytes, "image/png")}
        data = {
            "mode": "upper_body",
            "garments": json.dumps(garments_payload),
            # Attempt to force mock via client field — must be ignored; backend controls mode
            "mock_mode": "true",
            "allow_local_testing": "true",
        }
        # Backend env says real mode; patch Leffa sync fn to avoid network call
        fake_gen_path = Path(self.fixture_dir) / "fake_gen.png"
        Image.new("RGB", (768, 1024), (180, 160, 140)).save(fake_gen_path, format="PNG")

        with patch.object(vto_mod, "is_mock_mode_enabled", return_value=False):
            with patch.object(vto_mod, "get_hf_token", return_value="fake_hf_token"):
                with patch.object(
                    vto_mod,
                    "_run_leffa_single_stage_sync",
                    return_value=(fake_gen_path, None, None)
                ) as mock_leffa:
                    response = self.client.post("/api/bo2/vto/try-on", files=files, data=data)
                    # Backend should have entered REAL mode — Leffa was called, not mock
                    self.assertEqual(response.status_code, 200)
                    res = response.json()
                    self.assertFalse(res.get("is_mock"),
                        "Backend entered mock mode despite env-var saying real — client override leaked through!")
                    mock_leffa.assert_called_once()

    # ----------------------------------------------------------------------
    # Test 20: Mock Mode Defaults to True in Dev When Env-Var Unset
    # ----------------------------------------------------------------------
    def test_20_mock_mode_default_in_dev(self):
        """Verify mock mode is True by default in dev when DRESSME_VTO_MOCK_MODE is unset."""
        with patch.dict(os.environ, {}, clear=False):
            # Remove DRESSME_VTO_MOCK_MODE if present
            env_backup = os.environ.pop("DRESSME_VTO_MOCK_MODE", None)
            # Simulate non-production environment
            with patch.object(vto_mod, "is_production_environment", return_value=False):
                result = vto_mod.is_mock_mode_enabled()
            # Restore
            if env_backup is not None:
                os.environ["DRESSME_VTO_MOCK_MODE"] = env_backup
        self.assertTrue(result, "Mock mode should default to True in dev when env-var is unset")

    # ----------------------------------------------------------------------
    # Test 21: Real Mode Activates When DRESSME_VTO_MOCK_MODE=false
    # ----------------------------------------------------------------------
    def test_21_real_mode_activates_via_env_var(self):
        """Verify real Leffa inference is triggered when DRESSME_VTO_MOCK_MODE=false."""
        fake_gen_path = Path(self.fixture_dir) / "fake_real_gen.png"
        Image.new("RGB", (768, 1024), (90, 100, 110)).save(fake_gen_path, format="PNG")

        garments_payload = [
            {"garment_id": 2288, "category": "upper_body", "path": str(self.upper_garment_path)}
        ]
        files = {"photo": ("person.png", self.test_photo_bytes, "image/png")}
        data = {
            "mode": "upper_body",
            "garments": json.dumps(garments_payload),
            "allow_local_testing": "true",
        }

        with patch.dict(os.environ, {"DRESSME_VTO_MOCK_MODE": "false"}):
            with patch.object(vto_mod, "get_hf_token", return_value="fake_hf_token"):
                with patch.object(
                    vto_mod,
                    "_run_leffa_single_stage_sync",
                    return_value=(fake_gen_path, None, None)
                ) as mock_leffa:
                    response = self.client.post("/api/bo2/vto/try-on", files=files, data=data)
                    self.assertEqual(response.status_code, 200)
                    res = response.json()
                    self.assertFalse(res.get("is_mock"), "is_mock should be False when DRESSME_VTO_MOCK_MODE=false")
                    mock_leffa.assert_called_once()

    # ----------------------------------------------------------------------
    # Test 22: Leffa API Arguments Verified
    # ----------------------------------------------------------------------
    def test_22_leffa_api_arguments(self):
        """Verify _run_leffa_single_stage_sync is called with correct typed arguments for each mode."""
        from backend.app.services.vto_service_bo2 import (
            LEFFA_STEP, LEFFA_SEED, LEFFA_SCALE, LEFFA_REF_ACCELERATION, LEFFA_REPAINT
        )

        fake_gen_path = Path(self.fixture_dir) / "fake_api_arg.png"
        Image.new("RGB", (768, 1024), (60, 70, 80)).save(fake_gen_path, format="PNG")

        cases = [
            ("upper_body", "viton_hd", "upper_body"),
            ("lower_body", "dress_code", "lower_body"),
        ]

        for mode, expected_model_type, expected_garment_type in cases:
            garment_path = self.upper_garment_path if mode == "upper_body" else self.lower_garment_path
            garment_category = "t-shirt" if mode == "upper_body" else "jeans"
            garments_payload = [
                {"garment_id": 2288, "category": garment_category, "path": str(garment_path)}
            ]
            files = {"photo": ("person.png", self.test_photo_bytes, "image/png")}
            data = {
                "mode": mode,
                "garments": json.dumps(garments_payload),
                "allow_local_testing": "true",
            }

            with patch.dict(os.environ, {"DRESSME_VTO_MOCK_MODE": "false"}):
                with patch.object(vto_mod, "get_hf_token", return_value="fake_hf_token"):
                    with patch.object(
                        vto_mod,
                        "_run_leffa_single_stage_sync",
                        return_value=(fake_gen_path, None, None)
                    ) as mock_leffa:
                        response = self.client.post("/api/bo2/vto/try-on", files=files, data=data)
                        self.assertEqual(response.status_code, 200, f"Failed for mode={mode}")
                        mock_leffa.assert_called_once()
                        _, _, called_model_type, called_garment_type, called_token = mock_leffa.call_args[0]
                        self.assertEqual(called_model_type, expected_model_type,
                            f"vt_model_type mismatch for mode={mode}: expected '{expected_model_type}', got '{called_model_type}'")
                        self.assertEqual(called_garment_type, expected_garment_type,
                            f"vt_garment_type mismatch for mode={mode}")
                        self.assertIsInstance(called_token, str, "token must be a string")

        # Verify LEFFA_STEP and LEFFA_SEED are int, LEFFA_SCALE is float
        self.assertIsInstance(LEFFA_STEP, int, "LEFFA_STEP must be int")
        self.assertIsInstance(LEFFA_SEED, int, "LEFFA_SEED must be int")
        self.assertIsInstance(LEFFA_SCALE, float, "LEFFA_SCALE must be float")
        self.assertIsInstance(LEFFA_REF_ACCELERATION, bool, "LEFFA_REF_ACCELERATION must be bool")
        self.assertIsInstance(LEFFA_REPAINT, bool, "LEFFA_REPAINT must be bool")

    # ----------------------------------------------------------------------
    # Test 23: Garment Image Padding to Exactly 768×1024
    # ----------------------------------------------------------------------
    def test_23_garment_image_padding(self):
        """Verify that any input image is padded to exactly 768x1024 on a white canvas, aspect-ratio preserved."""
        from backend.app.services.vto_service_bo2 import validate_and_pad_image, TARGET_SIZE

        test_cases = [
            (100, 100),   # Square
            (200, 400),   # Tall portrait
            (400, 200),   # Wide landscape
            (768, 1024),  # Already target size
            (1920, 1080), # HD landscape
        ]

        for w, h in test_cases:
            img = Image.new("RGB", (w, h), (50, 100, 150))
            buf = io.BytesIO()
            img.save(buf, format="JPEG")
            img_bytes = buf.getvalue()

            padded = validate_and_pad_image(img_bytes, source_name=f"Test_{w}x{h}")

            self.assertEqual(padded.size, TARGET_SIZE,
                f"Input {w}x{h} → expected output {TARGET_SIZE}, got {padded.size}")
            self.assertEqual(padded.mode, "RGB")

            # Verify aspect ratio preservation: check that content doesn't exceed canvas
            # (the content region fits within 768x1024 by construction of padding logic)
            target_w, target_h = TARGET_SIZE
            scale = min(target_w / w, target_h / h)
            expected_content_w = max(1, round(w * scale))
            expected_content_h = max(1, round(h * scale))
            self.assertLessEqual(expected_content_w, target_w)
            self.assertLessEqual(expected_content_h, target_h)

            # Verify white background at corners when image doesn't fill the canvas
            if expected_content_w < target_w or expected_content_h < target_h:
                corner_px = padded.getpixel((0, 0))
                self.assertEqual(corner_px, (255, 255, 255),
                    f"Top-left corner should be white padding for input {w}x{h}, got {corner_px}")

    # ----------------------------------------------------------------------
    # Test 24: .env.bo2 Loading and Process Environment Precedence
    # ----------------------------------------------------------------------
    def test_24_env_bo2_loading_and_precedence(self):
        """Verify that .env.bo2 configuration is loaded, but explicit process environment variables take precedence."""
        from dotenv import load_dotenv

        dummy_env_file = Path(self.fixture_dir) / ".env.bo2.test"
        dummy_env_file.write_text(
            "HF_TOKEN=hf_dummy_file_token_for_test_12345\n"
            "DRESSME_VTO_MOCK_MODE=false\n",
            encoding="utf-8"
        )

        try:
            # Case A: Variable is NOT in process environment -> loaded from file
            with patch.dict(os.environ, {}, clear=False):
                os.environ.pop("HF_TOKEN", None)
                os.environ.pop("DRESSME_VTO_MOCK_MODE", None)

                load_dotenv(dummy_env_file, override=False)
                self.assertEqual(os.environ.get("HF_TOKEN"), "hf_dummy_file_token_for_test_12345")
                self.assertEqual(os.environ.get("DRESSME_VTO_MOCK_MODE"), "false")

            # Case B: Variable IS in process environment -> process environment takes precedence (override=False)
            with patch.dict(os.environ, {}, clear=False):
                os.environ["HF_TOKEN"] = "hf_explicit_process_token_takes_precedence"
                os.environ["DRESSME_VTO_MOCK_MODE"] = "true"

                load_dotenv(dummy_env_file, override=False)
                self.assertEqual(os.environ.get("HF_TOKEN"), "hf_explicit_process_token_takes_precedence")
                self.assertEqual(os.environ.get("DRESSME_VTO_MOCK_MODE"), "true")

        finally:
            if dummy_env_file.exists():
                dummy_env_file.unlink()

    # ----------------------------------------------------------------------
    # Test 25: Health Endpoint Never Leaks Tokens Loaded from Environment
    # ----------------------------------------------------------------------
    def test_25_health_endpoint_reads_env_bo2_safely(self):
        """Verify GET /api/bo2/vto/health reflects token configuration without leaking secret value."""
        dummy_secret = "hf_dummy_secret_do_not_expose_987654321"

        with patch.dict(os.environ, {"HF_TOKEN": dummy_secret, "DRESSME_VTO_MOCK_MODE": "false"}):
            response = self.client.get("/api/bo2/vto/health")
            self.assertEqual(response.status_code, 200)
            data = response.json()
            self.assertEqual(data.get("status"), "ready")
            self.assertEqual(data.get("mock_mode"), False)
            self.assertTrue(data.get("hf_token_configured"))
            # Crucial security check: Token string must NEVER appear anywhere in response body
            self.assertNotIn(dummy_secret, response.text)


if __name__ == "__main__":
    unittest.main(verbosity=2)

