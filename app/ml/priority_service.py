"""Advisory inference from an operator-managed local artifact."""

from functools import lru_cache
from pathlib import Path

from flask import current_app

from .priority import FEATURES, FLAGS, LABELS, MODEL_ID, RULE_ID, rule_priority


@lru_cache(maxsize=2)
def load_pipeline(path, modified_ns):
    import joblib
    import sklearn

    bundle = joblib.load(path)
    if (bundle["model_id"] != MODEL_ID or bundle["sklearn_version"] != sklearn.__version__
            or tuple(bundle["pipeline"].feature_names_in_) != FEATURES
            or set(bundle["pipeline"].classes_) != set(LABELS)):
        raise ValueError("Incompatible priority artifact")
    return bundle["pipeline"]


def recommend(report):
    row = {key: getattr(report, key) for key in FEATURES}
    for key in FLAGS:
        row[key] = int(row[key])
    if current_app.config["PRIORITY_MODEL_ENABLED"]:
        try:
            import pandas as pd

            path = Path(current_app.config["MODEL_PATH"])
            pipeline = load_pipeline(path, path.stat().st_mtime_ns)
            label = str(pipeline.predict(pd.DataFrame([row], columns=FEATURES))[0])
            if label not in LABELS:
                raise ValueError("Unknown prediction")
            return label, MODEL_ID
        except Exception as error:
            # A damaged artifact or missing ML dependency must not block intake.
            current_app.logger.warning("Using priority fallback (%s)", type(error).__name__)
    return rule_priority(row), RULE_ID
