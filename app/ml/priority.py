"""Shared feature contract and illustrative priority policy for the prototype."""

LABELS = ("critical", "high", "medium", "low")
ACCESS = ("Unknown", "Accessible", "Difficult", "Cut off")
CATEGORIES = ("disaster_type", "reported_severity", "accessibility")
COUNTS = ("people_affected", "trapped_count", "children_count", "elderly_count",
          "other_vulnerable_count")
FLAGS = ("has_medical_emergency", "medical_required", "rescue_required",
         "shelter_required", "food_required", "water_required")
FEATURES = CATEGORIES + COUNTS + FLAGS
MODEL_ID = "rf-synthetic-v1"
RULE_ID = "rules-v1"


def rule_priority(row):
    """First matching rule wins. These thresholds are development assumptions."""
    if row["trapped_count"] or row["reported_severity"] == "Critical":
        return "critical"
    if row["has_medical_emergency"] or row["rescue_required"] or row["accessibility"] == "Cut off" or row["reported_severity"] == "High":
        return "high"
    vulnerable = row["children_count"] + row["elderly_count"] + row["other_vulnerable_count"]
    if (row["reported_severity"] == "Moderate" or row["accessibility"] == "Difficult"
            or row["medical_required"] or vulnerable >= 3 or row["people_affected"] >= 10):
        return "medium"
    return "low"
