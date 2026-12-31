"""
ecovision_engine.py

Converts raw YOLO11 detections into fruit-aware quality indices, shelf-life
planning ranges, waste-risk scores, and sustainable action recommendations.

NOTE:
- Does NOT modify or retrain the existing YOLO model file `models/best.pt`.
- Separates *detection confidence* from *spoilage severity* so higher confidence
  in a Rotten detection produces LOWER quality and HIGHER waste risk (never
  inverted).
- Reuses per-fruit baseline rules from `services.decision_support.FRUIT_RULES`
  so single-scan and batch modules share consistent shelf-life baselines.
"""
from collections import Counter
from typing import Dict, List

from services.decision_support import FRUIT_RULES

# Classes the model was trained on
CLASSES = [
    "FreshApple",
    "FreshBanana",
    "FreshGrape",
    "FreshGuava",
    "FreshJujube",
    "FreshOrange",
    "FreshPomegranate",
    "FreshStrawberry",
    "RottenApple",
    "RottenBanana",
    "RottenGrape",
    "RottenGuava",
    "RottenJujube",
    "RottenOrange",
    "RottenPomegranate",
    "RottenStrawberry",
]

DENSE_SCENE_THRESHOLD = 15


def extract_fruit_name(label: str) -> str:
    if label.startswith("Fresh"):
        return label[len("Fresh"):]
    if label.startswith("Rotten"):
        return label[len("Rotten"):]
    return label


def compute_quality_score(label: str, confidence: float) -> float:
    """Compute a monotonic rule-based quality index (0-100).

    - Fresh:  higher detection confidence -> higher freshness index (60..100).
    - Rotten: higher detection confidence -> LOWER quality index (35..5).
    """
    conf = max(0.0, min(1.0, float(confidence)))
    if label.startswith("Fresh"):
        return round(60.0 + 40.0 * conf, 1)
    if label.startswith("Rotten"):
        return round(35.0 - 30.0 * conf, 1)
    return 50.0


def estimate_shelf_life_range(label: str, confidence: float) -> Dict[str, int]:
    """Estimate fruit-aware min/max remaining shelf life in days.

    Uses the shared baseline days from FRUIT_RULES instead of a single fixed
    0-10 day range for every fruit type. Values remain unvalidated planning
    estimates, not food-safety verdicts.
    """
    conf = max(0.0, min(1.0, float(confidence)))
    fruit = extract_fruit_name(label)
    base_days = float(FRUIT_RULES.get(fruit, {}).get("days", 7))

    if label.startswith("Fresh"):
        # Conservative factor based on detection certainty (0.55x to 0.95x of baseline)
        max_days = max(1, int(round(base_days * (0.55 + 0.40 * conf))))
        min_days = max(1, int(round(max_days * 0.45)))
    elif label.startswith("Rotten"):
        # Rotten detections should never suggest multi-day fresh storage
        max_days = 0 if conf >= 0.6 else 1
        min_days = 0
    else:
        max_days = max(1, int(round(base_days * 0.4)))
        min_days = 0
    return {"min_days": min_days, "max_days": max_days}


def analyze_food_waste_risk(label: str, quality_score: float) -> str:
    if label.startswith("Rotten"):
        return "Very High" if quality_score <= 20 else "High"
    if quality_score >= 85:
        return "Low"
    if quality_score >= 65:
        return "Medium"
    if quality_score >= 40:
        return "High"
    return "Very High"


def waste_risk_score(quality_score: float) -> float:
    """Return a numeric waste risk score (0 low - 1 high)."""
    return round(max(0.0, min(1.0, (100.0 - quality_score) / 100.0)), 3)


def generate_recommendation(label: str, risk: str) -> str:
    fruit = extract_fruit_name(label)
    rules = FRUIT_RULES.get(fruit)
    if risk == "Low":
        if rules:
            return (
                f"Store at {rules['temp_min']:g}-{rules['temp_max']:g} C and "
                f"~{rules['humidity']:g}% RH using FIFO/FEFO rotation."
            )
        return "Store under recommended cool conditions using FIFO/FEFO rotation."
    if risk == "Medium":
        return "Prioritize for early sale or discount; verify condition visually."
    if risk == "High":
        return "Hold for manual staff inspection; separate from fresh stock."
    return "Isolate immediately; if spoilage is confirmed, remove from sale and compost where allowed."


def summarize_detections(enriched: List[Dict]) -> Dict:
    """Aggregate detection-level insights and flag dense/crowded scenes."""
    total = len(enriched)
    fresh = sum(1 for d in enriched if str(d.get("label", "")).startswith("Fresh"))
    rotten = sum(1 for d in enriched if str(d.get("label", "")).startswith("Rotten"))
    class_counts = dict(Counter(d.get("label", "unknown") for d in enriched).most_common())
    spoiled_pct = round((rotten / total) * 100.0, 1) if total else 0.0
    dense_scene = total >= DENSE_SCENE_THRESHOLD
    return {
        "total_detected": total,
        "fresh_count": fresh,
        "rotten_count": rotten,
        "spoiled_percent": spoiled_pct,
        "class_counts": class_counts,
        "dense_scene": dense_scene,
        "scene_warning": (
            f"Dense pile/crate detected ({total} objects). Resizing crowded images to 640x640 "
            "shrinks individual fruits and can cause misclassifications (e.g., red apples "
            "resembling strawberries) and missed/occluded fruits. Verify manually and retake "
            "closer single-layer photos for higher reliability."
            if dense_scene
            else None
        ),
    }


def process_detections(detections: List[Dict]) -> List[Dict]:
    """Convert raw detections to enriched records for storage/display."""
    out = []
    for d in detections:
        label = d.get("label", "unknown")
        conf = float(d.get("confidence", 0.0))
        score = compute_quality_score(label, conf)
        shelf = estimate_shelf_life_range(label, conf)
        risk = analyze_food_waste_risk(label, score)
        risk_score = waste_risk_score(score)
        rec = generate_recommendation(label, risk)
        out.append(
            {
                "label": label,
                "confidence": conf,
                "quality_score": score,
                "quality_level": (
                    "Excellent"
                    if score >= 88
                    else "Good"
                    if score >= 74
                    else "Moderate"
                    if score >= 55
                    else "Poor"
                    if score >= 25
                    else "Very Poor"
                ),
                "shelf_life_min": shelf["min_days"],
                "shelf_life_max": shelf["max_days"],
                "waste_risk": risk,
                "waste_risk_score": risk_score,
                "recommendation": rec,
            }
        )
    return out
