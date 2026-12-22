"""Optional prompt-driven inference for a configured chat API.

The endpoint is vendor-neutral but must accept a chat-completions JSON request.
No request is made unless all three XIKEA_LLM_* settings are present.
"""

from __future__ import annotations

import json
import os

import httpx


SYSTEM_PROMPT = """You select one of the supplied candidate hourly occupancy windows.
Use only the measured history and the numeric model scores in the request.
The objective is the hour most likely to have occupancy, not burglary.
Return only JSON: {"selectedIndex": integer, "reason": "one short factual sentence"}.
selectedIndex must be one of the candidate indices. Never invent a new hour,
certainty, a person, or a security incident. If evidence is weak, select the
highest-score candidate and say that the evidence is limited."""

OCCUPANCY_PROMPT = """Classify whether a room is currently occupied using only
temperature, relative humidity, and humidity ratio. The model score is a
historical baseline from those same sensor features, not a guarantee.
Output ONLY JSON: {"occupancy": 0 or 1, "reason": "one short factual sentence"}.
Do not describe a burglary or identify a person. If the evidence is weak,
follow the baseline label indicated by modelScore >= 0.5 and say that the
sensor evidence is limited."""


def llm_configured() -> bool:
    return all(os.environ.get(key) for key in ("XIKEA_LLM_URL", "XIKEA_LLM_API_KEY", "XIKEA_LLM_MODEL"))


def _chat(system: str, user: dict) -> dict | None:
    if not llm_configured():
        return None
    url = os.environ["XIKEA_LLM_URL"]
    if not url.startswith("https://"):
        return None
    model = os.environ["XIKEA_LLM_MODEL"]
    request = {"model": model, "temperature": 0,
               "messages": [
                   {"role": "system", "content": system},
                   {"role": "user", "content": json.dumps(user)},
               ]}
    if model == "gpt-6-luna":
        request["reasoning_effort"] = "none"
        request["max_completion_tokens"] = 128
        request["response_format"] = {"type": "json_object"}
    try:
        response = httpx.post(url,
                              headers={"Authorization": f"Bearer {os.environ['XIKEA_LLM_API_KEY']}",
                                       "Content-Type": "application/json"},
                              json=request, timeout=8)
        response.raise_for_status()
        content = response.json()["choices"][0]["message"]["content"]
        return json.loads(content)
    except (httpx.HTTPError, KeyError, IndexError, ValueError, TypeError):
        return None


def select_hour(candidates: list[dict], history: list[dict]) -> tuple[int, str] | None:
    compact = [{"timestamp": row["timestamp"], "temperature": row["temperature"],
                "humidity": row["humidity"], "occupancy": row["occupancy"]}
               for row in history[-30:]]
    selected = _chat(SYSTEM_PROMPT, {"history": compact, "candidates": candidates})
    if selected is None:
        return None
    try:
        index = selected["selectedIndex"]
        if type(index) is not int or index not in {entry["index"] for entry in candidates}:
            return None
        return index, str(selected.get("reason", ""))[:120]
    except (KeyError, TypeError):
        return None


def classify_occupancy(sensor: dict, model_score: float) -> tuple[int, str] | None:
    selected = _chat(OCCUPANCY_PROMPT, {"sensor": sensor, "modelScore": round(model_score, 4)})
    if selected is None:
        return None
    try:
        result = selected["occupancy"]
        if type(result) is not int or result not in (0, 1):
            return None
        return result, str(selected.get("reason", ""))[:120]
    except (KeyError, TypeError):
        return None
