"""Re-evaluate the checked-in synthetic data and small, labelled text fixtures."""
import json
from datetime import datetime, timezone
from pathlib import Path
from statistics import median
from tempfile import TemporaryDirectory
from time import perf_counter

import joblib
import pandas as pd

from app.ml.duplicate_service import compare
from app.ml.priority import FEATURES
from ml_training.train_priority import train
from tests.unit.test_duplicate_detection import report


def main():
    data = pd.read_csv("ml_training/data/synthetic_priority_v1.csv")
    assert data.provenance.eq("synthetic").all() and not data[list(FEATURES)].duplicated().any()
    with TemporaryDirectory() as temp:
        metrics = train(data, Path(temp))
        model = joblib.load(Path(temp)/"priority_model.joblib")["pipeline"]
        sample = data.loc[[0], list(FEATURES)].copy()
        sample["disaster_type"] = "Fictional unseen category"
        durations = []
        for _ in range(30):
            start = perf_counter()
            label = model.predict(sample)[0]
            durations.append(1000*(perf_counter()-start))
        assert label in metrics["matrix_order"]
    metrics.update(evaluated=datetime.now(timezone.utc).isoformat(), class_counts=data.priority.value_counts().to_dict(),
                   duplicate_feature_rows=0, unseen_category_label=str(label), median_prediction_ms=median(durations))
    cases = [
        ("identical", "Water entered the school kitchen", "Water entered the school kitchen", True),
        ("typo", "School kitchen flooding", "School kithcen flooding", True),
        ("unrelated", "Urgent medical help", "Food delivery needed", False),
        ("short", "ആ", "ആ", True),
        ("Malayalam", "സ്കൂളിൽ വെള്ളം കയറി", "സ്കൂളിൽ വെള്ളം കയറി!", True),
        ("translation", "Flood water at school", "സ്കൂളിൽ വെള്ളം കയറി", True),
        ("separate households at shared landmark", "Need water at school shelter", "Need water at school shelter", False),
    ]
    metrics["candidate_checks"] = []
    for name, first, other, expected in cases:
        start = perf_counter()
        flagged = bool(list(compare(report(description=first), [report(description=other, contact_number="9000000002")])))
        metrics["candidate_checks"].append(dict(case=name, same_report=expected, flagged=flagged,
                                                elapsed_ms=round((perf_counter()-start)*1000, 3)))
    Path("docs/testing/results/ml.json").write_text(json.dumps(metrics, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
