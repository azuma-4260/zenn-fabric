"""Fabric が書き出した Files/export/*.csv から、記事に使う軽い集計表を fabric/results に作る。
CSV が1つでも欠けているか、別の実行の結果が混ざっていれば、何も書き換えずに止まる。
uv run --with numpy --with pandas --with pyarrow --with scipy python fabric/tools/summarize.py 書き出した CSV のフォルダ
"""
import ast
import runpy
import sys
import tempfile
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).parents[1]
lib = runpy.run_path(str(ROOT / "minami_lib.Notebook/notebook-content.py"))
C = lib["COUNTS"]
KEEP = ["cell_y", "cell_x", "lat", "lon", "country", "country_ja", "lat_band", "n_all", "n_house", "notched", "ns_all", "ns_all_lo", "ns_all_hi", "ns_all_n",
        "ew_all", "ns_side", "ns_side_lo", "ns_side_hi", "ns_side_n", "sun", "sun_lo", "sun_hi", "street", "street_lo", "street_hi"]
STAMP = ["region", "source", "version", "min_ns", "built"]  # minami_lib の export が CSV に付ける、どの実行の結果かの印
ROOF_FROM = 1000  # 広い屋根の例で数える面積の下限(m2)
# 公開に要る CSV。region、地図、手順どおりの min_ns、表の名前
RUNS = [
    ("kagawa", "gsi", "0", ["cells", "group"]),
    ("kagawa", "overture", "0", ["cells", "group"]),
    ("japan", "gsi", "0", ["cells", "group", "north", "latitude", "confirm", "capitals", "bases", "bases_each", "foreign", "thresholds"]),
    ("world", "overture", "400", ["cells", "group", "north", "latitude", "countries", "north_countries", "confirm", "borders", "borders_summary", "borders_counts", "borders_run", "thresholds"]),
    ("kagawa_roofs", "gsi", "0", ["roofs"]),
    ("kagawa_roofs", "overture", "0", ["roofs"]),
]
nb = (ROOT / "confirm.Notebook/notebook-content.py").read_text()
at = nb.index("PILOT = [")
PILOT = ast.literal_eval(nb[at + 8:nb.index("\n]", at) + 2])


def in_pilot(c):
    """当初の下見に重なる区画なら 1。confirm ノートブックと同じ式"""
    seen, k = np.zeros(len(c), bool), lib["CELL"]
    for _, _, w, s, e, n in PILOT:
        seen |= ((c.cell_x < e * k) & (c.cell_x + 1 > w * k) & (c.cell_y < n * k) & (c.cell_y + 1 > s * k)).to_numpy()
    return seen.astype(int)


def short(v):
    """有効数字4桁。丸めたために1倍ちょうどになる値は、1倍より上か下かが分かるように丸めない"""
    s = f"{v:.4g}"
    return str(float(v)) if float(s) == 1 != v else s


def load(src):
    """公開に要る CSV を全部読み、同じ実行の結果がそろっていることを確かめて、{(region, 地図, 表): 印を外した表} を返す。
    1つの地図では、どの region も同じ版でなければならない。基地の輪郭に使った Overture の版(release)も同じ"""
    tables, bad, versions = {}, [], {"gsi": {}, "overture": {}}
    for region, source, min_ns, names in RUNS:
        built = {}
        for name in names:
            f = src / f"{region}_{source}_{name}.csv"
            if not f.exists():
                bad.append(f"{f.name}: 無い")
                continue
            need = STAMP + ["release"] * name.startswith("bases")
            # 国の符号の NA(ナミビア)を空欄と読み違えない
            d = pd.read_csv(f, dtype=dict.fromkeys(need, str), keep_default_na=False, na_values=[""], low_memory=False)
            if d.empty or not set(need) <= set(d) or d[need].isna().any(axis=None):
                bad.append(f"{f.name}: どの実行の結果かの印が無い。join_roads から動かし直す")
                continue
            if len(d[need].drop_duplicates()) > 1:
                bad.append(f"{f.name}: 1つの表に別の実行の結果が混ざっている")
                continue
            run = d[need].iloc[0]
            if (run.region, run.source) != (region, source):
                bad.append(f"{f.name}: 中身は {run.region} の {run.source}")
            if run.min_ns != min_ns:
                bad.append(f"{f.name}: min_ns が {run.min_ns}。手順では {min_ns}")
            if name == "roofs" and set(d.big_from) != {ROOF_FROM}:
                bad.append(f"{f.name}: big_from が {sorted(set(d.big_from))}。手順では {ROOF_FROM}")
            built.setdefault(run.built, []).append(f.name)
            versions[source].setdefault(run.version, []).append(f.name)
            if "release" in need:
                versions["overture"].setdefault(run.release, []).append(f.name)
            tables[region, source, name] = d.drop(columns=need).assign(**{"version": run.version} if name == "group" else {})
        if len(built) > 1:
            bad.append(f"{region} の {source}: join_roads を動かした時刻が違う結果が混ざっている {built}")
    bad += [f"{source}: 地図の版が違う結果が混ざっている {v}" for source, v in versions.items() if len(v) > 1]
    if bad:
        sys.exit("公開する表は書き換えていない。足りない CSV を取り、古い工程を動かし直す\n" + "\n".join(bad))
    return tables


def counts(c):
    return c[["cell_y", "cell_x"]].assign(pilot=in_pilot(c)).join(c[C])


def publish(tables):
    """公開する表を {(フォルダ, ファイル名): 表} で返す"""
    out = {}
    # 読者が最初に試す香川県の正解。400棟に満たない区画も残す
    for source in ("gsi", "overture"):
        out[source, "kagawa_counts.csv"] = counts(tables["kagawa", source, "cells"])
        out[source, "kagawa_group.csv"] = tables["kagawa", source, "group"]
        out[source, "kagawa_roofs.csv"] = tables["kagawa_roofs", source, "roofs"]
    for region, source, _, names in RUNS:
        if region not in ("japan", "world"):
            continue
        c = tables[region, source, "cells"]
        c = c[c.enough].copy()
        c["lat"], c["lon"] = c.lat.round(3), c.lon.round(3)
        k = c[KEEP].copy()
        k[["lat", "lon"]] = k[["lat", "lon"]].astype(str)
        out[source, f"{region}_cells.csv"] = k
        out[source, f"{region}_counts.csv"] = counts(c)
        for t in names:
            if t not in ("cells", "north", "thresholds"):
                out["overture" if t.startswith("bases") else source, f"{region}_{t}.csv"] = tables[region, source, t]
        out[source, "japan_thresholds_counts.csv"] = tables[region, source, "thresholds"]
        n = tables[region, source, "north"]
        n["place"] = np.where(n.country == "JPN", "日本", np.where(n.cell_y >= 0, "海外の北半球", "海外の南半球"))
        # 日本とほぼ同じ緯度の海外。「海外の北半球」の一部なので、行を写して足す
        n = pd.concat([n, n[(n.country != "JPN") & n.lat_band.isin(["N30", "N35", "N40"])].assign(place="海外の北緯30〜45度")])
        q = lambda p: lambda s: s.quantile(p)
        out[source, f"{region}_north.csv"] = n.groupby(["place", "n"]).agg(
            cells=("south", "size"), short=("south", lambda s: s.isna().sum()), south_median=("south", "median"), south_q25=("south", q(.25)), south_q75=("south", q(.75)),
            south_over90=("south", lambda s: (s >= .9).sum()), sunny_median=("sunny", "median"), sunny_over90=("sunny", lambda s: (s >= .9).sum())).reset_index()
    return out


def main(src, results=ROOT / "results"):
    tables = publish(load(src))
    results.mkdir(parents=True, exist_ok=True)
    # 全部を仮の場所に書き終えてから移す。途中で失敗しても、新旧の表が混ざらない
    with tempfile.TemporaryDirectory(dir=results) as t:
        for (folder, name), d in tables.items():
            (Path(t) / folder).mkdir(exist_ok=True)
            (results / folder).mkdir(exist_ok=True)
            d.replace([np.inf, -np.inf], np.nan).to_csv(Path(t) / folder / name, index=False, float_format=short if len(d) > 1000 else "%.7g")
        for (folder, name), d in tables.items():
            p = (Path(t) / folder / name).replace(results / folder / name)
            print(folder, name, len(d), f"{p.stat().st_size / 1e6:.2f}MB")


if __name__ == "__main__":
    main(Path(sys.argv[1]))
