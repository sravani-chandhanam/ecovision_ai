"""Transparent batch decision rules; defaults are illustrative and unvalidated.

The fruit-day, storage-target, and risk weights below are planning defaults only.
Validate them against local handling guidance and observed outcomes before using
them for operational or food-safety decisions.
"""

from __future__ import annotations

from datetime import date
import math
from typing import Any


FRUIT_RULES: dict[str, dict[str, float]] = {
    "Apple": {"days": 21, "temp_min": 0, "temp_max": 4, "humidity": 90},
    "Banana": {"days": 7, "temp_min": 13, "temp_max": 15, "humidity": 90},
    "Grape": {"days": 10, "temp_min": 0, "temp_max": 2, "humidity": 90},
    "Guava": {"days": 7, "temp_min": 8, "temp_max": 10, "humidity": 90},
    "Jujube": {"days": 14, "temp_min": 0, "temp_max": 5, "humidity": 75},
    "Orange": {"days": 21, "temp_min": 4, "temp_max": 10, "humidity": 85},
    "Pomegranate": {"days": 30, "temp_min": 5, "temp_max": 7, "humidity": 90},
    "Strawberry": {"days": 5, "temp_min": 0, "temp_max": 2, "humidity": 90},
}

QUALITY_FACTORS = {
    "Excellent": 1.0,
    "Good": 0.8,
    "Moderate": 0.6,
    "Poor": 0.35,
    "Severely deteriorated": 0.1,
}

VISUAL_RISK_FACTORS = {
    "appearance": {
        "normal": 0.0,
        "minor_discoloration": 0.15,
        "noticeable_discoloration": 0.4,
        "severe_discoloration": 0.75,
        "not_checked": 0.0,
    },
    "bruising": {
        "none": 0.0,
        "minor": 0.15,
        "moderate": 0.4,
        "severe": 0.75,
        "not_checked": 0.0,
    },
    "mold": {
        "not_observed": 0.0,
        "observed": 1.0,
        "not_checked": 0.0,
    },
    "surface": {
        "intact": 0.0,
        "minor_damage": 0.15,
        "moderate_damage": 0.4,
        "severe_damage": 0.75,
        "not_checked": 0.0,
    },
}

MAX_BATCH_IMAGES = 8
MAX_IMAGE_BYTES = 10 * 1024 * 1024


def assess_batch(batch: dict[str, Any]) -> dict[str, Any]:
    """Return transparent, unvalidated planning estimates for a batch."""
    fruit_type = batch["fruit_type"]
    rules = FRUIT_RULES[fruit_type]
    fresh_count = int(batch.get("fresh_count") or 0)
    rotten_count = int(batch.get("rotten_count") or 0)
    observed = fresh_count + rotten_count
    quantity = max(0, int(batch.get("quantity") or 0))
    grade = batch.get("quality_grade")
    quality_details = batch.get("quality_details") or {}
    temperature = batch.get("storage_temperature")
    humidity = batch.get("humidity")
    received = date.fromisoformat(batch["date_received"])
    days_in_storage = max(0, (date.today() - received).days)

    if not observed:
        image_count = int(batch.get("image_count") or 0)
        no_detection_message = (
            "Inspection photos were recorded, but YOLO returned no Fresh/Rotten fruit detections; "
            "a human review is needed."
            if image_count
            else "Inspect the batch from multiple sides to establish its condition."
        )
        return {
            "condition": "No fruit detection" if image_count else "Not inspected",
            "shelf_life_min": None,
            "shelf_life_max": None,
            "risk_score": None,
            "risk_level": "Unassessed",
            "priority_score": None,
            "risk_factors": [no_detection_message],
            "recommended_action": (
                "Review the images manually and repeat the inspection with the fruit clearly visible."
                if image_count
                else "Capture and review batch inspection images."
            ),
            "estimate_basis": (
                "No Fresh/Rotten model observations are available; no shelf-life or risk score was estimated."
            ),
        }

    rotten_share = rotten_count / observed
    if rotten_count and fresh_count:
        condition = "Mixed"
    elif rotten_count:
        condition = "Rotten observed"
    else:
        condition = "Fresh observed"

    factors: list[str] = []
    grade_factor = QUALITY_FACTORS.get(grade, 0.6)
    remaining_days = rules["days"] * grade_factor - days_in_storage
    if grade:
        factors.append(f"Staff-recorded visual grade: {grade}.")
    else:
        factors.append("No staff visual grade recorded; a conservative default was used.")

    visual_risk = 0.0
    for field, values in VISUAL_RISK_FACTORS.items():
        value = quality_details.get(field, "not_checked")
        visual_risk = max(visual_risk, values.get(value, 0.0))
        if value not in {"not_checked", "normal", "none", "not_observed", "intact"}:
            factors.append(f"Staff visual checklist recorded {field.replace('_', ' ')}: {value.replace('_', ' ')}.")
    if quality_details.get("mold") == "observed":
        factors.append("Staff observed possible mold; separate the batch for human review.")

    temp_deviation = 0.0
    if temperature is not None:
        temperature = float(temperature)
        if temperature < rules["temp_min"]:
            temp_deviation = rules["temp_min"] - temperature
        elif temperature > rules["temp_max"]:
            temp_deviation = temperature - rules["temp_max"]
        remaining_days -= temp_deviation * 0.5
        factors.append(
            f"Storage temperature is {temperature:.1f}°C; "
            f"the planning range for {fruit_type} is "
            f"{rules['temp_min']:.0f}–{rules['temp_max']:.0f}°C."
        )
    else:
        factors.append("Storage temperature is missing; the estimate is less certain.")

    humidity_deviation = 0.0
    if humidity is not None:
        humidity_deviation = abs(float(humidity) - rules["humidity"])
        remaining_days -= max(0.0, humidity_deviation - 10.0) / 20.0
        factors.append(
            f"Storage humidity is {float(humidity):.0f}%; "
            f"the planning target for {fruit_type} is about {rules['humidity']:.0f}%."
        )
    else:
        factors.append("Storage humidity is missing; the estimate is less certain.")

    if rotten_count:
        remaining_days = 0.0
        factors.append(
            f"YOLO observed Rotten in {rotten_count} of {observed} fruit detections "
            "across the submitted views; detections are not a unique-fruit count."
        )
    else:
        factors.append(
            f"YOLO observed Fresh in {fresh_count} detections across the submitted views; "
            "detections are not a unique-fruit count."
        )

    remaining_days = max(0.0, remaining_days)
    shelf_min = max(0, math.floor(remaining_days * 0.75))
    shelf_max = max(shelf_min, math.ceil(remaining_days * 1.25))
    shelf_urgency = 1.0 if shelf_max <= 1 else 0.7 if shelf_max <= 3 else 0.35 if shelf_max <= 7 else 0.1
    grade_risk = max(1.0 - grade_factor, visual_risk)
    environment_risk = min(1.0, (temp_deviation / 10.0) + (humidity_deviation / 100.0))
    missing_environment = int(temperature is None) + int(humidity is None)
    risk_score = min(
        100.0,
        100.0
        * (
            0.4 * rotten_share
            + 0.25 * grade_risk
            + 0.25 * shelf_urgency
            + 0.1 * environment_risk
        )
        + 5.0 * missing_environment,
    )
    if rotten_count:
        risk_score = max(risk_score, 60.0)
    if quality_details.get("mold") == "observed":
        risk_score = max(risk_score, 75.0)
    risk_level = (
        "Critical"
        if risk_score >= 75
        else "High"
        if risk_score >= 55
        else "Medium"
        if risk_score >= 30
        else "Low"
    )

    if rotten_count or quality_details.get("mold") == "observed":
        recommended_action = "Separate and inspect affected fruit; prioritize human review before sale or use."
    elif risk_level in {"Critical", "High"}:
        recommended_action = "Prioritize this batch for inspection and rotation; verify storage conditions."
    elif risk_level == "Medium":
        recommended_action = "Review the batch soon and rotate it ahead of lower-risk stock."
    else:
        recommended_action = "Continue monitoring and rotate using first-in, first-out practice."

    priority_score = round(risk_score * math.log2(quantity + 1), 1)
    if risk_level in {"High", "Critical"}:
        factors.append(f"{quantity} units are currently recorded in this batch.")
    if days_in_storage:
        factors.append(f"Date-received record indicates {days_in_storage} day(s) in storage.")

    return {
        "condition": condition,
        "shelf_life_min": shelf_min,
        "shelf_life_max": shelf_max,
        "risk_score": round(risk_score, 1),
        "risk_level": risk_level,
        "priority_score": priority_score,
        "risk_factors": factors,
        "recommended_action": recommended_action,
        "estimate_basis": "Unvalidated planning rules; not a food-safety determination.",
    }


def validate_measurement(temperature: Any, humidity: Any) -> tuple[float, float]:
    try:
        temp_value = float(temperature)
        humidity_value = float(humidity)
    except (TypeError, ValueError) as exc:
        raise ValueError("Temperature and humidity must be numeric.") from exc
    if not math.isfinite(temp_value) or not -30 <= temp_value <= 60:
        raise ValueError("Temperature must be between -30 and 60 °C.")
    if not math.isfinite(humidity_value) or not 0 <= humidity_value <= 100:
        raise ValueError("Humidity must be between 0 and 100%.")
    return temp_value, humidity_value
