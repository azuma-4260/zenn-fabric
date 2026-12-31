"""Power BI の画面に出る値が、公開した集計表と合っているかを確かめる。ワークスペースの表定義 minami_cells に、画面と同じ絞り込みで問い合わせる。
uv run --with ms-fabric-cli --with pandas python fabric/tools/check_map.py
"""
from pathlib import Path

import pandas as pd
from fx import PBI, call, items

R = Path(__file__).parents[1] / "results"
SAY = {"南北比": "ns_all", "南北比(道が東か西)": "ns_side", "数えた家": "ns_all_n", "数えた家(道が東か西)": "ns_side_n", "道の影響を除いた南北比": "sun", "道の力": "street"}
CI = {"南北比の95%区間": "ns_all", "南北比(道が東か西)の95%区間": "ns_side"}
MODEL = items()["minami_cells.SemanticModel"]


def ask(region, *by):
    """画面のページと同じ絞り込みで、列 by ごとの値を出す"""
    names = [*SAY, *CI, "区画の数"]
    q = "EVALUATE SUMMARIZECOLUMNS(" + ", ".join([f"cell_stats[{c}]" for c in by] + [f'TREATAS({{"{region}"}}, cell_stats[region])', "TREATAS({TRUE()}, cell_stats[enough])"] + [f'"{n}", [{n}]' for n in names]) + ")"
    rows = call("POST", f"{PBI}/datasets/{MODEL}/executeQueries", json={"queries": [{"query": q}], "serializerSettings": {"includeNulls": True}}).json()["results"][0]["tables"][0]["rows"]
    d = pd.DataFrame(rows).rename(columns=lambda c: c.split("[")[-1].rstrip("]")).rename(columns=SAY)
    return d.set_index(list(by)).sort_index() if by else d


def differ(name, got, want, columns, digits=5.1e-4):
    """got と want で値が違う行の数を返す。公開表の区画別の値は有効数字4桁なので、丸めの分だけは違ってよい"""
    want = want.sort_index()
    if not got.index.equals(want.index):
        return [f"{name}: 行がそろわない(画面 {len(got)}、公開表 {len(want)})"]
    out = []
    for c in columns:
        a, b = got[c].astype(float), want[c].astype(float)
        off = (a.isna() != b.isna()) | ((a / b - 1).abs() > digits)
        out += [f"{name}: {c} が違う行が{off.sum()}"] if off.any() else []
    return out


bad, seen = [], 0
for region, table in (("world", "overture/world_cells.csv"), ("japan", "gsi/japan_cells.csv")):
    got, want = ask(region, "cell_y", "cell_x"), pd.read_csv(R / table).set_index(["cell_y", "cell_x"])
    seen += len(got)
    bad += differ(table, got, want, SAY.values())
    for m, c in CI.items():
        ends = got[m].str.extract(r"^([\d.]+)〜([\d.]+)倍$").astype(float).set_axis([f"{c}_lo", f"{c}_hi"], axis=1)
        for k in ends:
            off = (ends[k].isna() != want.sort_index()[k].isna()) | ((ends[k] - want.sort_index()[k]).abs() > 0.0051 + want.sort_index()[k] * 5e-4)
            bad += [f"{table}: {k} が違う区画が{off.sum()}"] if off.any() else []

got, want = ask("world", "country_ja"), pd.read_csv(R / "overture/world_countries.csv").set_index("country_ja")
seen += len(got)
bad += differ("world_countries.csv", got.rename(columns={"street": "street_ns", "区画の数": "cells"}), want, ["cells", "ns_side", "sun", "street_ns"], 1e-6)

got, want = ask("japan").iloc[0], pd.read_csv(R / "gsi/japan_group.csv").query("cells_used == '400棟以上'").set_index("name")
seen += 1
bad += [f"japan_group.csv: {k} が違う" for k in ("ns_all", "ns_side", "sun", "street") if abs(got[k] / want.ratio[k] - 1) > 1e-6]
bad += [f"japan_group.csv: {k} の棟数が違う" for k in ("ns_all", "ns_side") if got[f"{k}_n"] != want.n[k]]
print("照合した行", seen, "合わないもの", *(bad or ["なし"]), sep="\n" if bad else " ")
raise SystemExit(bool(bad))
