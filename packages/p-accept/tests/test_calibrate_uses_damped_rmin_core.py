"""`p-accept calibrate` fits r_min_core the way Stage B serves it, whatever the feature file stored."""

import argparse
import json

import numpy as np
import pytest

from p_accept import cli
from p_accept.calibration import FEATURE_COLUMNS_V2, PriorAdjustedCalibrator

CORE = ("r_novelty", "r_methodology", "r_experiments")


def _rows(damped_stored):
    rng = np.random.default_rng(0)
    rows = []
    for i in range(60):
        f = {k: float(v) for k, v in zip(FEATURE_COLUMNS_V2, rng.uniform(0.0, 1.0, len(FEATURE_COLUMNS_V2)))}
        low, second, _ = sorted(f[k] for k in CORE)
        f["r_min_core"] = 0.5 * low + 0.5 * second if damped_stored else low
        rows.append({"paper_id": f"P{i}", "y_accept": int(f["r_overall"] + 0.3 * rng.normal() > 0.5), "features_v2": f})
    return rows


def _calibrate(tmp_path, rows, name):
    src, out = tmp_path / f"{name}.json", tmp_path / f"{name}_cal.json"
    src.write_text(json.dumps({"rows": rows}))
    assert cli.cmd_calibrate(argparse.Namespace(features_json=str(src), pipeline="v2", out=str(out))) == 0
    return PriorAdjustedCalibrator.load(out)


def test_calibrate_fits_the_served_damped_r_min_core(tmp_path):
    strict_rows, damped_rows = _rows(damped_stored=False), _rows(damped_stored=True)
    from_strict = _calibrate(tmp_path, strict_rows, "strict")
    from_damped = _calibrate(tmp_path, damped_rows, "damped")

    i = from_strict.feature_names.index("r_min_core")
    served_mean = np.mean([r["features_v2"]["r_min_core"] for r in damped_rows])
    assert from_strict.feature_means[i] == pytest.approx(served_mean)
    assert from_strict.weights == pytest.approx(from_damped.weights)
    assert from_strict.intercept == pytest.approx(from_damped.intercept)
