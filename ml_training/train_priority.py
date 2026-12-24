"""Generate synthetic scenarios, evaluate on held-out rows, and save the fitted pipeline."""

import hashlib
import json
from pathlib import Path
from random import Random

import joblib
import pandas as pd
import sklearn
from sklearn.compose import ColumnTransformer
from sklearn.ensemble import RandomForestClassifier
from sklearn.metrics import accuracy_score, classification_report, confusion_matrix
from sklearn.model_selection import train_test_split
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder

from app.ml.priority import ACCESS, CATEGORIES, COUNTS, FEATURES, FLAGS, LABELS, MODEL_ID, rule_priority

ROOT = Path(__file__).resolve().parents[1]
SEED = 42


def synthetic_dataset(size=2400):
    rng = Random(SEED)
    rows = []
    while len(rows) < size:
        total = rng.choice([1, 2, 3, 4, 5, 6, 8, 12, 20, 50])
        children = rng.randint(0, total // 2)
        elderly = rng.randint(0, (total - children) // 2)
        row = dict(disaster_type=rng.choice(["Flood", "Fire", "Storm", "Landslide", "Other"]),
                   reported_severity=rng.choice(["Low", "Moderate", "High", "Critical"]),
                   accessibility=rng.choice(ACCESS), people_affected=total,
                   trapped_count=rng.randint(1, total) if rng.random() < .12 else 0,
                   children_count=children, elderly_count=elderly,
                   other_vulnerable_count=rng.randint(0, total - children - elderly))
        for key in FLAGS:
            row[key] = int(rng.random() < .18)
        if not any(row[key] for key in FLAGS[1:]):
            row["water_required"] = 1
        row.update(priority=rule_priority(row), provenance="synthetic")
        rows.append(row)
    return pd.DataFrame(rows).drop_duplicates(subset=list(FEATURES)).reset_index(drop=True)


def train(data, output_dir):
    if set(data.provenance) != {"synthetic"} or set(data.priority) != set(LABELS):
        raise ValueError("This development trainer requires synthetic examples of all four classes.")
    X_train, X_test, y_train, y_test = train_test_split(
        data[list(FEATURES)], data.priority, test_size=.25, stratify=data.priority, random_state=SEED)
    transform = ColumnTransformer([
        ("categories", OneHotEncoder(handle_unknown="ignore"), list(CATEGORIES)),
        ("numbers", "passthrough", list(COUNTS + FLAGS))])
    pipeline = Pipeline([("features", transform), ("forest", RandomForestClassifier(
        n_estimators=160, class_weight="balanced", random_state=SEED))])
    pipeline.fit(X_train, y_train)
    predictions = pipeline.predict(X_test)
    report = dict(model_id=MODEL_ID, provenance="synthetic", seed=SEED,
                  sklearn_version=sklearn.__version__, train_rows=len(X_train), test_rows=len(X_test),
                  dataset_sha256=hashlib.sha256(data.to_csv(index=False, lineterminator="\n").encode()).hexdigest(),
                  accuracy=accuracy_score(y_test, predictions),
                  classification=classification_report(y_test, predictions, labels=LABELS,
                                                       output_dict=True, zero_division=0),
                  matrix_order=LABELS, confusion_matrix=confusion_matrix(
                      y_test, predictions, labels=LABELS).tolist())
    output_dir.mkdir(parents=True, exist_ok=True)
    artifact = output_dir / "priority_model.joblib"
    temporary = artifact.with_suffix(".tmp")
    joblib.dump(dict(model_id=MODEL_ID, sklearn_version=sklearn.__version__, pipeline=pipeline),
                temporary, compress=3)
    temporary.replace(artifact)
    (output_dir / "priority_evaluation.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    return report


if __name__ == "__main__":
    dataset = synthetic_dataset()
    dataset.to_csv(ROOT / "ml_training/data/synthetic_priority_v1.csv", index=False)
    print(json.dumps(train(dataset, ROOT / "models_artifacts"), indent=2))
