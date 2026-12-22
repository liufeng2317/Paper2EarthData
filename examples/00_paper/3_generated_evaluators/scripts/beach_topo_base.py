"""The base product of beach_topo (beyond the study): the organisers' rebuild in the request's form. The authors' product does not
fit that form (their grid resampled to the native one: 61 % of the beach cells, DeltaDTM not kept on its valid cells,
values off the beach domain), and no other complete product exists, so the base is built here from the task input
with the article's method as far as the test environment allows.

    <inversionagent python> -m examples.00_paper.3_generated_evaluators.scripts.beach_topo_base [--check]   # -> BASES/beach_topo/

Method (article Sects. 3.1-3.2): the 17 features of Table 1; the labels joined to the beach cells by (tile_id, row,
col); a random 70/15/15 split (seed 42); gradient-boosted trees with early stopping on the validation part. Departures:
sklearn's HistGradientBoostingRegressor in place of XGBoost and no SMOGN rebalancing (neither package is in the
environment). Tiles: DeltaDTM on its valid beach cells, the prediction on the void beach cells, NoData -9999 elsewhere.
--check: RMSE and MAE against the LiDAR support per region, beside the authors' on the cells they cover."""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from ...common.paths import get

ROOT = Path(__file__).resolve().parents[4]
INPUT = ROOT / "examples" / "00_paper" / "cases" / "beach_topo" / "data" / "input"
SUPPORT = ROOT / "examples" / "00_paper" / "cases" / "beach_topo" / "evaluation" / "reference" / "package_reference" / "independent"
OUT = get("evaluator_data") / "base_products" / "beach_topo"
FEATURES = [f"B{b}_{p}p" for b in (2, 3, 4, 8) for p in (20, 50, 80)] + ["X", "Y", "Coast_dis", "In_dis", "Co_ratio"]
KEY = ["tile_id", "row", "col"]
SEED = 42
# OpenMP on every core spends the time in synchronisation on 17,000 samples (28 min without an end; 2 s per 300
# iterations on 4 threads)
os.environ.setdefault("OMP_NUM_THREADS", "4")


def _cells(tile: str) -> pd.DataFrame:
    return pd.read_parquet(INPUT / "features_cells" / f"features_{tile}.parquet")


def fit():
    from sklearn.ensemble import HistGradientBoostingRegressor
    lab = pd.read_parquet(INPUT / "atl03_labels_public.parquet")
    cells = pd.concat([_cells(t) for t in sorted(lab["tile_id"].unique())], ignore_index=True)
    d = lab[KEY + ["elevation_egm2008"]].merge(cells[KEY + FEATURES + ["has_all_s2_features"]], on=KEY)
    d = d[d["has_all_s2_features"]].dropna(subset=FEATURES).reset_index(drop=True)
    idx = np.random.default_rng(SEED).permutation(len(d))
    n_tr, n_va = int(0.70 * len(d)), int(0.15 * len(d))
    tr, va, te = idx[:n_tr], idx[n_tr:n_tr + n_va], idx[n_tr + n_va:]
    X, y = d[FEATURES].to_numpy(np.float64), d["elevation_egm2008"].to_numpy(np.float64)
    best = None
    for lr in (0.03, 0.06, 0.1):                       # tuned on the validation part only
        for leaf in (15, 31, 63):
            m = HistGradientBoostingRegressor(learning_rate=lr, max_leaf_nodes=leaf, max_iter=2000,
                                              early_stopping=False, random_state=SEED)
            m.fit(X[tr], y[tr])
            errs = [np.sqrt(np.mean((p - y[va]) ** 2)) for p in m.staged_predict(X[va])]
            k = int(np.argmin(errs))
            if best is None or errs[k] < best[0]:
                best = (errs[k], lr, leaf, k + 1)
    _, lr, leaf, n_iter = best
    m = HistGradientBoostingRegressor(learning_rate=lr, max_leaf_nodes=leaf, max_iter=n_iter, early_stopping=False,
                                      random_state=SEED).fit(X[tr], y[tr])
    e = m.predict(X[te]) - y[te]
    report = {"seed": SEED, "model": f"HistGradientBoostingRegressor (lr {lr}, max_leaf_nodes {leaf}, {n_iter} iterations)",
              "features": FEATURES, "n_labels_joined": len(d), "n_train": len(tr), "n_validation": len(va),
              "n_test": len(te), "test": {"rmse": round(float(np.sqrt(np.mean(e ** 2))), 3),
                                          "mae": round(float(np.mean(np.abs(e))), 3), "bias": round(float(e.mean()), 3)}}
    return m, report


def build() -> dict:
    import rasterio
    m, report = fit()
    man = pd.read_csv(INPUT / "feature_grid_manifest.csv").set_index("tile_id")
    tiles = sorted(p.name.replace("deltadtm_v1_1_native1as_", "").replace(".tif", "")
                   for p in (INPUT / "deltadtm_target_tiles").glob("*.tif"))
    OUT.mkdir(parents=True, exist_ok=True)
    filled = {}
    for t in tiles:
        c = _cells(t)
        with rasterio.open(INPUT / "deltadtm_target_tiles" / f"deltadtm_v1_1_native1as_{t}.tif") as src:
            prof = src.profile
        assert (prof["height"], prof["width"]) == (man.loc[t, "height"], man.loc[t, "width"]), t
        a = np.full((prof["height"], prof["width"]), -9999.0, np.float32)
        gap = c["is_deltadtm_gap"].to_numpy()
        a[c["row"][~gap], c["col"][~gap]] = c["DeltaDTM"].to_numpy()[~gap]
        g = c[gap & c["has_all_s2_features"].to_numpy()]
        a[g["row"], g["col"]] = m.predict(g[FEATURES].to_numpy(np.float64)).astype(np.float32)
        filled[t] = len(g)
        prof.update(dtype="float32", nodata=-9999.0, count=1, compress="deflate")
        with rasterio.open(OUT / f"{t}.tif", "w", **prof) as dst:
            dst.write(a, 1)
    report.update(n_predict=sum(filled.values()), per_tile_filled=filled,
                  notes="organisers' rebuild for the evaluator-generation base product: article Table 1 features, "
                        "70/15/15 split, sklearn gradient boosting in place of XGBoost, no SMOGN")
    (OUT / "run_report.json").write_text(json.dumps(report, indent=1) + "\n")
    return report


def check() -> dict:
    """RMSE / MAE against the LiDAR support per region: the base on every support cell and on the void cells within
    [-2, 10] m, and the base beside the authors on the cells the authors cover."""
    import rasterio
    out = {}
    for f in sorted(SUPPORT.glob("support_*.parquet")):
        s = pd.read_parquet(f)
        v = np.full(len(s), np.nan)
        for t, i in s.groupby("tile_id").indices.items():
            with rasterio.open(OUT / f"{t}.tif") as r:
                a = r.read(1)
            v[i] = a[s["row"].to_numpy()[i], s["col"].to_numpy()[i]]
        v[v == -9999] = np.nan
        lid = s["lidar_egm2008_m"].to_numpy(np.float64)

        def stats(mask, est):
            e = est[mask] - lid[mask]
            return {"n": int(mask.sum()), "rmse": round(float(np.sqrt(np.mean(e ** 2))), 3),
                    "mae": round(float(np.mean(np.abs(e))), 3)}
        auth = s["author_bilinear_egm2008_m"].to_numpy(np.float64)
        cov = np.isfinite(auth) & np.isfinite(v)
        void = (s["source_class"].to_numpy() == 2) & np.isfinite(v) & (lid >= -2) & (lid <= 10)
        out[f.stem.replace("support_", "")] = {
            "coverage": round(float(np.isfinite(v).mean()), 4), "all": stats(np.isfinite(v), v),
            "void_-2_10": stats(void, v), "author_covered": {"base": stats(cov, v), "authors": stats(cov, auth)}}
    return out


if __name__ == "__main__":
    res = check() if "--check" in sys.argv else build()
    print(json.dumps(res, indent=1))
