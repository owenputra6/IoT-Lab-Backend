"""Focused integration checks for trained artifacts and both API paths."""

from __future__ import annotations

import os
from pathlib import Path
import unittest
from unittest.mock import Mock, patch

from fastapi.testclient import TestClient
import joblib
from app import app
from train import load_data, partition
from xikea.llm import classify_occupancy, select_hour


class PipelineTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        os.environ["XIKEA_API_KEY"] = "test-secret"
        cls.client = TestClient(app)

    def test_trained_artifacts_and_chronological_split(self):
        self.assertEqual(self.client.get("/health").json()["models"], 2)
        artifact_names = sorted(p.name for p in Path("models").glob("*.joblib"))
        self.assertEqual(artifact_names, ["occupancy_model.joblib", "time_recommender_model.joblib"])
        for name in artifact_names:
            self.assertEqual(set(joblib.load(Path("models") / name)), {"DHT11", "DHT22"})
        df, report = load_data(Path("../dataset.csv"), "DHT22")
        splits = partition(df.timestamp)
        self.assertEqual(report["invalid_header_rows"], 2)
        self.assertLess(df.timestamp[splits == "train"].max(), df.timestamp[splits == "validation"].min())
        self.assertLess(df.timestamp[splits == "validation"].max(), df.timestamp[splits == "test"].min())

    def test_telemetry_inference_and_auth(self):
        body = {"temperature": 23.2, "humidity": 28.3, "humidityRatio": 0.0049, "sampleId": 123, "sensorType": "DHT22"}
        self.assertEqual(self.client.post("/tb/predict", json=body).status_code, 401)
        result = self.client.post("/tb/predict", json=body, headers={"X-API-Key": "test-secret"})
        self.assertEqual(result.status_code, 200, result.text)
        self.assertIn(result.json()["occupancy"], (0, 1))
        self.assertEqual(result.json()["sampleId"], 123)
        self.assertEqual(result.json()["sensorType"], "DHT22")
        body["sensorType"] = "DHT11"
        result_dht11 = self.client.post("/tb/predict", json=body, headers={"X-API-Key": "test-secret"})
        self.assertEqual(result_dht11.status_code, 200, result_dht11.text)
        self.assertEqual(result_dht11.json()["sensorType"], "DHT11")

    def test_button_recommendation_and_invalid_sample(self):
        headers = {"X-API-Key": "test-secret"}
        empty = self.client.post("/recommend", json={"history": []}, headers=headers)
        self.assertEqual(empty.status_code, 422)
        bad = self.client.post("/predict", json={"temperature": 23, "humidity": 200}, headers=headers)
        self.assertEqual(bad.status_code, 422)
        request = {"method": "getRecommendation", "params": {"history": [
            {"timestamp": "2026-12-17T09:00:00+07:00", "temperature": 23, "humidity": 28, "occupancy": 0},
            {"timestamp": "2026-12-17T09:00:20+07:00", "temperature": 23, "humidity": 28, "occupancy": 1},
        ]}}
        response = self.client.post("/tb/recommend", json=request, headers=headers)
        self.assertEqual(response.status_code, 200, response.text)
        self.assertIn("recommendedStart", response.json())
        self.assertEqual(response.json()["basedOnSamples"], 2)
        self.assertEqual(response.json()["sensorType"], "DHT22")
        request["params"]["sensorType"] = "DHT11"
        self.assertEqual(self.client.post("/tb/recommend", json=request, headers=headers).status_code, 200)

    def test_optional_llm_prompt_accepts_only_a_supplied_hour(self):
        settings = {"XIKEA_LLM_URL": "https://example.test/v1/chat/completions",
                    "XIKEA_LLM_MODEL": "mock-model", "XIKEA_LLM_API_KEY": "mock-key"}
        candidates = [{"index": 3, "start": "2026-12-17T11:00:00+07:00", "modelScore": 0.7}]
        fake_response = Mock()
        fake_response.json.return_value = {"choices": [{"message": {"content": '{"selectedIndex":3,"reason":"Highest score."}'}}]}
        with patch.dict(os.environ, settings), patch("xikea.llm.httpx.post", return_value=fake_response) as mock_http:
            self.assertEqual(select_hour(candidates, []), (3, "Highest score."))
            self.assertIn("You select", mock_http.call_args.kwargs["json"]["messages"][0]["content"])
            fake_response.json.return_value = {"choices": [{"message": {"content": '{"selectedIndex":999}'}}]}
            self.assertIsNone(select_hour(candidates, []))

    def test_prompted_occupancy_requires_binary_result(self):
        settings = {"XIKEA_LLM_URL": "https://example.test/v1/chat/completions",
                    "XIKEA_LLM_MODEL": "mock-model", "XIKEA_LLM_API_KEY": "mock-key"}
        fake_response = Mock()
        fake_response.json.return_value = {"choices": [{"message": {"content": '{"occupancy":1,"reason":"Sensor pattern."}'}}]}
        with patch.dict(os.environ, settings), patch("xikea.llm.httpx.post", return_value=fake_response):
            self.assertEqual(classify_occupancy({"temperature": 23, "humidity": 28, "humidityRatio": 0.005}, .6), (1, "Sensor pattern."))
            fake_response.json.return_value = {"choices": [{"message": {"content": '{"occupancy":2}'}}]}
            self.assertIsNone(classify_occupancy({"temperature": 23, "humidity": 28, "humidityRatio": 0.005}, .6))

        enabled = {**settings, "XIKEA_LLM_OCCUPANCY_ENABLED": "1"}
        with patch.dict(os.environ, enabled), patch("app.classify_occupancy", return_value=(1, "Sensor pattern.")):
            result = self.client.post("/tb/predict", json={"temperature": 23, "humidity": 28},
                                      headers={"X-API-Key": "test-secret"})
            self.assertEqual(result.status_code, 200, result.text)
            self.assertEqual(result.json()["inferenceSource"], "llm_prompt_with_model_baseline")


if __name__ == "__main__":
    unittest.main()
