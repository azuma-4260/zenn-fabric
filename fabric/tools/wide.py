"""公開した区画別の棟数から、約100km四方のまとまりを単位にした95%区間と、日本の区画を建物の多さで分けた表、面積や条件を変えて数え直した表を作る。
Fabric が書き出した CSV は要らない。summarize.py で *_counts.csv を作り直したら、これも動かす。
uv run --with numpy --with pandas python fabric/tools/wide.py
"""
from pathlib import Path

import numpy as np
import pandas as pd

R = Path(__file__).parents[1] / "results"
COUNTS = [f"{o}_{r}" for o in "ENWS" for r in "ENWSX"]  # 開いた側_道の方角。X は25m以内に道が無い
# 名前: (分子の開いた側, 分母の開いた側, 道の方角)
PICK = {"ns_all": ("S", "N", "ENWSX"), "ew_all": ("E", "W", "ENWSX"), "ns_side": ("S", "N", "EW"), "ew_side": ("E", "W", "NS")} | {f"ns_{r.lower()}": ("S", "N", r) for r in "ENWS"}
MIN_BLOCKS = 5  # まとまりがこれより少ないと、選び直した区間は狭く出すぎるので、空欄にする(method.md の3節)


def load(source):
    """区画別の棟数に、国と緯度の帯を付けた表"""
    k = "gsi/japan" if source == "gsi" else "overture/world"
    c, d = pd.read_csv(R / f"{k}_counts.csv"), pd.read_csv(R / f"{k}_cells.csv", usecols=["cell_y", "cell_x", "country", "country_ja", "lat_band"])
    return c.merge(d, on=["cell_y", "cell_x"], validate="1:1")


def block(t, km=100):
    """区画が入る、約 km 四方のまとまりの番号"""
    y = np.floor((t.cell_y + 0.5) / 20 * 110.95 / km)
    x = np.floor((t.cell_x + 0.5) / 20 * 111.32 * np.cos(np.radians((y + 0.5) * km / 110.95)) / km)
    return pd.MultiIndex.from_arrays([y.astype(int), x.astype(int)])


def ratios(m):
    """棟数(最後の軸が COUNTS)から比を出す"""
    with np.errstate(divide="ignore", invalid="ignore"):
        out = {k: np.divide(*(sum(m[..., COUNTS.index(f"{side}_{r}")] for r in roads) for side in (a, b))) for k, (a, b, roads) in PICK.items()}
        # ew_over_ns: 東西の偏りの大きさ ÷ 南北の偏りの大きさ。偏りの大きさは、1倍から何倍離れているか(向きは問わない)
        far = {k: np.abs(np.log(out[k])) for k in ("ns_side", "ew_side")}
        return out | {"sun": np.sqrt(out["ns_n"] * out["ns_s"]), "street": np.sqrt(out["ns_s"] / out["ns_n"]), "ew_over_ns": np.exp(far["ew_side"] - far["ns_side"])}


def wide(t, names, km=100, times=20000):
    """区画の表をひとまとめにした比と、まとまりを単位に選び直した95%区間"""
    b = t[COUNTS].groupby(block(t, km)).sum().to_numpy(float)
    at, out = ratios(b.sum(0)), {"cells": len(t), "blocks": len(b)}
    draw = ratios(np.random.default_rng(1).multinomial(len(b), np.full(len(b), 1 / len(b)), size=times) @ b) if len(b) >= MIN_BLOCKS else None
    for k in names:
        # 0棟があると比を決められない。選び直した回に1回でもあれば、区間の端も決まらない
        ok = lambda v: bool((np.isfinite(v) & (v > 0)).all())
        lo, hi = np.quantile(draw[k], [0.025, 0.975]) if draw and ok(draw[k]) else (np.nan, np.nan)
        out |= {k: at[k] if ok(at[k]) else np.nan, k + "_lo": lo, k + "_hi": hi}
    return out


def quarter(t):
    """南か北に開いた棟数の少ない順に区画を並べ、棟数の合計で4等分した、1〜4の番号"""
    n = t[[k for k in COUNTS if k[0] in "SN"]].sum(axis=1)
    n = n.loc[t.assign(n=n).sort_values(["n", "cell_y", "cell_x"]).index]
    return ((n.cumsum() - n / 2) / n.sum() * 4).astype(int).reindex(t.index) + 1


def density(t):
    t = t.assign(n=t[[k for k in COUNTS if k[0] in "SN"]].sum(axis=1), quarter=quarter(t), block=block(t))
    rows = []
    for q, d in t.groupby("quarter"):
        north, by = ratios(d[COUNTS].to_numpy(float))["ns_n"], d.groupby("block")
        rows.append({"quarter": q, "n_min": d.n.min(), "n_max": d.n.max()} | wide(d, ("ns_all", "ns_side", "ew_side", "ns_n", "ns_s", "sun", "street"))
                    | {"cells_north_under_1": int((north < 1).sum()), "blocks_north_under_1": int((ratios(by[COUNTS].sum().to_numpy(float))["ns_n"] < 1).sum()), "largest_block": by.n.sum().max() / d.n.sum()})
    return pd.DataFrame(rows)


def with_now(t):
    """条件を変えた棟数の表に、今の条件(40〜300㎡)の行を足す。面積の初めの3つの帯を足すと、今の条件になる"""
    now = t[t.limit.isin(["40-80", "80-150", "150-300"])].groupby(["cell_y", "cell_x"], as_index=False)[COUNTS].sum()
    return pd.concat([now.assign(limit="40-300"), t], ignore_index=True)


def thresholds(t):
    return pd.DataFrame({"limit": k, "n": int(d[[c for c in COUNTS if c[0] in "SN"]].to_numpy().sum())} | wide(d, ("ns_all", "ew_all", "ns_side", "ew_side", "ns_n", "ns_s", "sun", "street")) for k, d in with_now(t).groupby("limit", sort=False))


def countries(t):
    return pd.DataFrame({"country": k, "country_ja": ja} | wide(d, ("ns_side", "ew_side", "ew_over_ns", "sun", "street")) for (k, ja), d in t.groupby(["country", "country_ja"])).sort_values(["cells", "country"], ascending=[False, True])


def latitude(t):
    rows = []
    for (band, place), d in t.groupby(["lat_band", np.where(t.country == "JPN", "日本", "ほか")]):
        by = d.groupby("country")
        each = pd.Series(ratios(by[COUNTS].sum().to_numpy(float))["ns_side"], by.size().index)[by.size() >= 10]
        rows.append({"lat_band": band, "place": place} | wide(d, ("ns_side", "ew_side")) | {"countries": len(each), "countries_over_1": int((each > 1).sum()), "country_median": each.median()})
    return pd.DataFrame(rows)


def tables():
    gsi, osm = load("gsi"), load("overture")
    return {f"{k}/japan_thresholds.csv": thresholds(pd.read_csv(R / k / "japan_thresholds_counts.csv")) for k in ("gsi", "overture")} | {
            "gsi/japan_density.csv": density(gsi[gsi.pilot == 0]), "overture/japan_density.csv": density(osm[osm.country == "JPN"]),
            "overture/world_countries_wide.csv": countries(osm), "overture/world_latitude_wide.csv": latitude(osm)}


if __name__ == "__main__":
    for name, d in tables().items():
        d.to_csv(R / name, index=False, float_format="%.7g")
        print(name, len(d))
