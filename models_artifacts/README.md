# Model artifacts

Training writes the local development pipeline to `priority_model.joblib` and per-class metrics to `priority_evaluation.json`. The binary is excluded from Git. Regenerate it with `python -m ml_training.train_priority`. Only load an operator-controlled artifact from a trusted path. Joblib deserialization can execute code. Keep the artifact outside user-upload directories.
