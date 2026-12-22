"""Shared sensor and temporal feature construction for training and serving."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
import math

import numpy as np

OCC_FEATURES = ["Temperature", "Humidity", "HumidityRatio"]
TIME_FEATURES = [
    "temperature", "humidity", "humidity_ratio", "occupancy_prediction",
    "recent_occupancy_rate", "temperature_delta", "target_hour_sin",
    "target_hour_cos", "target_weekday_sin", "target_weekday_cos",
    "horizon_hours",
]


def humidity_ratio(temperature: float, humidity: float) -> float:
    psat = 6.112 * math.exp(17.67 * temperature / (temperature + 243.5))
    vapor = psat * humidity / 100.0
    return 0.622 * vapor / (1013.25 - vapor)


def recommend_features(
    now: datetime,
    temperature: float,
    humidity: float,
    ratio: float,
    occupancy_prediction: int,
    recent_occupancy_rate: float,
    temperature_delta: float,
    target: datetime,
) -> list[float]:
    horizon = (target - now).total_seconds() / 3600.0
    hour = target.hour
    weekday = target.weekday()
    return [
        temperature, humidity, ratio, float(occupancy_prediction),
        recent_occupancy_rate, temperature_delta,
        math.sin(2 * math.pi * hour / 24), math.cos(2 * math.pi * hour / 24),
        math.sin(2 * math.pi * weekday / 7), math.cos(2 * math.pi * weekday / 7),
        horizon,
    ]


def candidate_hours(now: datetime, count: int = 24) -> list[datetime]:
    next_hour = now.replace(minute=0, second=0, microsecond=0) + timedelta(hours=1)
    return [next_hour + timedelta(hours=i) for i in range(count)]


def require_aware_timestamp(value: str) -> datetime:
    parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if parsed.tzinfo is None:
        raise ValueError("timestamp needs a UTC offset, e.g. 2026-12-17T14:00:00+07:00")
    return parsed.astimezone(timezone.utc)


def finite_sensor(temperature: float, humidity: float, ratio: float) -> None:
    if not all(np.isfinite([temperature, humidity, ratio])):
        raise ValueError("sensor values must be finite")
    if not -10 <= temperature <= 60 or not 0 <= humidity <= 100 or not 0 <= ratio <= 0.1:
        raise ValueError("sensor values outside plausible DHT11 range")
