"""Power BI の画面に出る値が、公開した集計表と合っているかを確かめる。ワークスペースの表定義 minami_cells に、画面と同じ絞り込みで問い合わせる。
uv run --with ms-fabric-cli --with pandas python fabric/tools/check_map.py
"""
from pathlib import Path

import pandas as pd
from fx import PBI, call, items

R = Path(__file__).parents[1] / "results"
SAY = {"南北比": "ns_all", "南北比(道が東か西)": "ns_side", "道が北の家と南の家で平均した南北比": "sun", "道の力": "street", "数えた家": "ns_all_n", "数えた家(道が東か西)": "ns_side_n", "区画の数": "cells"}
CI = {"南北比の95%区間": "ns_all", "南北比(道が東か西)の95%区間": "ns_side"}
RATIOS = ["ns_all", "ns_side", "sun", "street"]


MAPS = {"world": "overture", "japan": "gsi"}


def ask(region, *by):
    """画面のページと同じ絞り込みで、列 by ごとの値を出す"""
    q = "EVALUATE SUMMARIZECOLUMNS(" + ", ".join([f"cell_stats[{c}]" for c in by] + [f'TREATAS({{"{region}"}}, cell_stats[region])', f'TREATAS({{"{MAPS[region]}"}}, cell_stats[source])', "TREATAS({TRUE()}, cell_stats[enough])"] + [f'"{n}", [{n}]' for n in [*SAY, *CI]]) + ")"
    rows = call("POST", f"{PBI}/datasets/{items()['minami_cells.SemanticModel']}/executeQueries", json={"queries": [{"query": q}], "serializerSettings": {"includeNulls": True}}).json()["results"][0]["tables"][0]["rows"]
    d = pd.DataFrame(rows).rename(columns=lambda c: c.split("[")[-1].rstrip("]")).rename(columns=SAY)
    return d.set_index(list(by)).sort_index() if by else d


def differ(name, got, want, ratios, counts, digits=1e-6):
    """got と want の違いを返す。棟数と区画の数は完全に、比は相対誤差 digits まで一致すること。空欄どうしは同じとみなす"""
    want = want.sort_index()
    if not got.index.equals(want.index):
        return [f"{name}: 行がそろわない(画面 {len(got)}、公開表 {len(want)})"]
    out = []
    for c in [*ratios, *counts]:
        a, b = got[c].astype(float), want[c].astype(float)
        off = ~((a.isna() & b.isna()) | ((a == b) if c in counts else ((a / b - 1).abs() <= digits)))
        out += [f"{name}: {c} が違う行が{off.sum()}"] if off.any() else []
    return out


def differ_ci(name, got, want):
    """区間の文字と、公開表の上下端の違いを返す。画面は小数2桁、公開表は有効数字4桁に丸めている"""
    want, out = want.sort_index(), []
    for m, c in CI.items():
        empty = want[f"{c}_lo"].isna() | want[f"{c}_hi"].isna()
        ends = got[m].str.extract(r"^([\d.]+)〜([\d.]+)倍$").astype(float)
        near = [(ends[i] - want[f"{c}_{e}"]).abs() <= 0.0051 + want[f"{c}_{e}"] * 5e-4 for i, e in enumerate(("lo", "hi"))]
        off = ~((empty & (got[m] == "計算できない")) | (~empty & near[0] & near[1]))
        out += [f"{name}: {m} が違う行が{off.sum()}"] if off.any() else []
    return out


def total(table):
    """まとめの表の「400棟以上」を、画面の合計と同じ1行の形にする"""
    d = pd.read_csv(R / table).query("cells_used == '400棟以上'").set_index("name")
    return pd.DataFrame([{k: d.ratio[k] for k in RATIOS} | {f"{k}_n": d.n[k] for k in ("ns_all", "ns_side")} | {"cells": d.cells["ns_all"]}])


def main():
    bad, seen = [], 0
    for region, folder in MAPS.items():
        table = f"{folder}/{region}_cells.csv"
        got, want = ask(region, "cell_y", "cell_x"), pd.read_csv(R / table).assign(cells=1).set_index(["cell_y", "cell_x"])
        lost = differ(table, got, want, RATIOS, ["ns_all_n", "ns_side_n", "cells"], 5.1e-4)  # 区画別の公開表は有効数字4桁
        bad += lost + (differ_ci(table, got, want) if got.index.equals(want.sort_index().index) else [])
        whole = f"{folder}/{region}_group.csv"
        bad += differ(whole, ask(region), total(whole), RATIOS, ["ns_all_n", "ns_side_n", "cells"])
        seen += len(got) + 1
    got = ask("world", "country_ja")
    want = pd.read_csv(R / "overture/world_countries.csv").rename(columns={"street_ns": "street", "houses_ns": "ns_all_n"}).set_index("country_ja")
    bad += differ("overture/world_countries.csv", got, want, RATIOS, ["ns_all_n", "cells"])
    seen += len(got)
    print("照合した行", seen, "合わないもの", *(bad or ["なし"]), sep="\n" if bad else " ")
    raise SystemExit(bool(bad))


if __name__ == "__main__":
    main()
