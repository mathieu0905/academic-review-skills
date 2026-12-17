"""Replay frozen ICLR 2025 features. Pool quality is absent, so SoS is off."""
import json
from pathlib import Path

import numpy as np
from scipy.special import expit, logit
from sklearn.metrics import brier_score_loss, log_loss, roc_auc_score

from p_accept.calibration import PriorAdjustedCalibrator
from p_accept.cli import DEFAULT_WEIGHTS_V2_JSON, DEFAULT_WEIGHTS_PW_JSON, lookup_venue_params


def replay(path):
    data = json.loads(path.read_text())
    rows = data["rows"]
    targets = [r["y_accept"] for r in rows]
    pi, noise, reviewers = lookup_venue_params("ICLR", 2025)

    def evidence(weights, features):
        cal = PriorAdjustedCalibrator.load(weights)
        x = np.asarray([[r[f] for f in cal.feature_names] for r in features])
        return cal.predict_log_likelihood_ratio(x, venue_noise_ratio=noise, venue_n_reviewers=reviewers)

    features = [r["features_v2"] for r in rows]
    for f in features:
        core = sorted([f["r_novelty"], f["r_methodology"], f["r_experiments"]])
        f["r_min_core"] = np.mean(core[:2])
    lw = evidence(DEFAULT_WEIGHTS_V2_JSON, features)
    pw = evidence(DEFAULT_WEIGHTS_PW_JSON, rows)
    print(data["model"], len(rows), "alpha Brier log_loss AUROC")
    for alpha in (0, .2, .35, .5, .65, 1):
        pred = expit(logit(pi) + (1-alpha)*lw + alpha*pw)
        print(alpha, *(round(metric(targets, pred), 4)
                       for metric in (brier_score_loss, log_loss, roc_auc_score)))


if __name__ == "__main__":
    for dataset in sorted((Path(__file__).resolve().parents[1]/"results/v26").glob("*clean_N60_codex*json")):
        replay(dataset)
