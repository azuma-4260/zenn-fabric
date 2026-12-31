"""Power BI のレポートの定義 fabric/minami_map.Report を作る。表定義(minami_cells)の ID は fx.py deploy が埋める。
python3 fabric/tools/make_report.py
"""
import json
import shutil
from pathlib import Path

OUT = Path(__file__).parents[1] / "minami_map.Report"
SCHEMA = "https://developer.microsoft.com/json-schemas/fabric/item/report"
TABLE, INK, SUB, FONT = "cell_stats", "#191919", "#666666", "Segoe UI"
# 出典。(文字, リンク先)の並び。書き方は idea/plan/data.md にある。地図の版は集計表から出す
OSM = (("建物と道路: © ", None), ("OpenStreetMap contributors", "https://www.openstreetmap.org/copyright"), (", Overture Maps Foundation を加工して作成。この集計は ", None), ("ODbL 1.0", "https://opendatacommons.org/licenses/odbl/1-0/"), (" で公開。国の境目: Made with Natural Earth", None))
GSI = (("出典:国土地理院ウェブサイト(", None), ("https://github.com/gsi-cyberjapan/optimal_bvmap", "https://github.com/gsi-cyberjapan/optimal_bvmap"), (")。国土地理院 最適化ベクトルタイルを加工して作成。国の境目: Made with Natural Earth", None))
# 色は表定義の「…の色」と同じ区切り
LEGEND = (("#0E3D7E", "北が3倍以上"), ("#257DE0", "2〜3倍"), ("#84B9F3", "1.5〜2倍"), ("#CFE2F8", "1〜1.5倍"), ("#A6A6A6", "同じか計算できない"), ("#F9CFCD", "1〜1.5倍"), ("#F08A87", "1.5〜2倍"), ("#DC3C3D", "2〜3倍"), ("#8E1B1F", "南が3倍以上"))
PAGES = {
    "world": {
        "tab": "世界", "region": "world", "map_source": "overture", "who": "(道が東か西の家だけ)", "ratio": "南北比(道が東か西)", "count": "数えた家(道が東か西)", "credit": (("世界全体では一部の点(1万点まで)だけを描く。国や地域で絞ると、残りの点も出る。", None), *OSM), "other": ("南北比", "全部の家の南北比"),
        "title": "世界の家は、南と北のどちらに開いているか",
        "note": "横が経度、縦が緯度で、点1つが約5km四方の区画。最寄りの道が東か西にある家だけで、南に開いた家が北に開いた家の何倍あるかを数えた。南か北に開いた家が400棟以上ある区画だけを載せた。数えた家が少ない点の値は不確かなので、押すと出る95%区間も見てください",
        "map": 900, "x": None, "y": None,
    },
    "japan": {
        "tab": "日本", "region": "japan", "map_source": "gsi", "who": "", "ratio": "南北比", "count": "数えた家", "credit": GSI, "other": ("南北比(道が東か西)", "道が東か西にある家だけの南北比"),
        "title": "日本の家は、南と北のどちらに開いているか",
        "note": "横が経度、縦が緯度で、点1つが約5km四方の区画。南に開いた家が北に開いた家の何倍あるかを数えた。南か北に開いた家が400棟以上ある区画だけを載せた",
        "map": 660, "x": (118.5, 150.5), "y": (24, 46),  # 日本の形が横に伸びない範囲
    },
}


def lit(v):
    v = str(v).lower() if isinstance(v, bool) else f"{v}D" if isinstance(v, (int, float)) else "'" + v.replace("'", "''") + "'"
    return {"expr": {"Literal": {"Value": v}}}


def color(v):
    return {"solid": {"color": lit(v)}}


def field(name, kind="Measure", source=None):
    return {kind: {"Expression": {"SourceRef": source or {"Entity": TABLE}}, "Property": name}}


def show(*names, kind="Measure"):
    return {"projections": [{"field": field(n, kind), "queryRef": f"{TABLE}.{n}", "nativeQueryRef": n} for n in names]}


def props(selector=None, **kw):
    return [{"properties": {k: v if isinstance(v, (dict, list)) else lit(v) for k, v in kw.items()}} | ({"selector": selector} if selector else {})]


def visual(kind, box, query=None, objects=None, alt="", **container):
    """box は x、y、幅、高さ"""
    x, y, w, h = box
    frame = {"title": props(show=False), "background": props(show=False), "border": props(show=False), "padding": props(top=0, bottom=0, left=0, right=0), "general": props(altText=alt)} | container
    return {
        "position": {"x": x, "y": y, "z": 0, "width": w, "height": h, "tabOrder": 0},
        "visual": {"visualType": kind, **({"query": {"queryState": query}} if query else {}), "objects": objects or {}, "visualContainerObjects": frame, "drillFilterOtherVisuals": True},
    }


def text(box, *runs, **kw):
    """runs は (文字, 大きさ, 色, 太字[, リンク先])"""
    line = [{"value": v, "textStyle": {"fontFamily": FONT, "fontSize": f"{size}pt", "color": c} | ({"fontWeight": "bold"} if bold else {})} | ({"url": url[0]} if url and url[0] else {}) for v, size, c, bold, *url in runs]
    return visual("textbox", box, objects={"general": [{"properties": {"paragraphs": [{"textRuns": line}]}}]}, **kw)


def card(box, measure, label, size):
    every = {"id": "default"}
    return visual("cardVisual", box, {"Data": show(measure)}, {
        "value": props(every, fontSize=size, fontFamily=FONT, bold=False, labelDisplayUnits="1", fontColor=color(INK if label else SUB), horizontalAlignment="left", textWrap=True),
        "label": props(every, show=True, text=label, fontSize=9, fontColor=color(SUB), position="aboveValue", horizontalAlignment="left") if label else props(every, show=False),
        "layout": props(every, paddingUniform=0),
        "outline": props(every, show=False),
        "padding": props(every, paddingUniform=2),
    }, alt=label or measure)


def only(page, column, value):
    """ページの絞り込み。閲覧する人は外せない"""
    return {
        "name": f"{page}_{column}", "field": field(column, "Column"), "type": "Categorical", "howCreated": "User", "isHiddenInViewMode": True, "isLockedInViewMode": True,
        "filter": {"Version": 2, "From": [{"Name": "c", "Entity": TABLE, "Type": 0}], "Where": [{"Condition": {"In": {
            "Expressions": [field(column, "Column", {"Source": "c"})], "Values": [[lit(value)["expr"]]]}}}]},
    }


def page(p):
    ratio, count, (other, other_label), wide = p["ratio"], p["count"], p["other"], p["map"]
    left, width, top = 24 + wide + 20, 1212 - wide, 178 if p["region"] == "world" else 134  # 右の列の左端と、「選んだ場所」の上端
    axis = lambda span: props(show=True, showAxisTitle=False, gridlineShow=False, **(dict(zip(("start", "end"), span)) if span else {}))
    v = {
        "title": text((24, 12, 1232, 36), (p["title"], 18, INK, True), alt=p["title"]),
        "note": text((24, 50, 900, 40), (p["note"], 9, SUB, False), alt=p["note"]),
        "map": visual("scatterChart", (24, 100, wide, 536), {"X": show("lon", kind="Column"), "Y": show("lat", kind="Column"), "Tooltips": show("場所", ratio, f"{ratio}の95%区間", count)}, {
            "general": props(dataVolume=10000),
            "categoryAxis": axis(p["x"]),
            "valueAxis": axis(p["y"]),
            "bubbles": props(bubbleSize=-30, markerShape="square"),
            "zoom": props(show=True, showOnCategoryAxis=True, showOnValueAxis=True),
            "legend": props(show=False),
            "dataPoint": [{"properties": {"fill": {"solid": {"color": {"expr": field(f"{ratio}の色")}}}}, "selector": {"data": [{"dataViewWildcard": {"matchingOption": 1}}]}}],
        }, alt=f"{p['tab']}の区画ごとの南北比の地図。横が経度、縦が緯度"),
        "legend": text((24, 640, 900, 24), *(run for c, name in LEGEND for run in (("● ", 11, c, False), (f"{name}   ", 9, SUB, False))), ("青は1倍未満(丸める前の値)", 9, SUB, False), alt="点の色の意味。青は北、赤は南。" + "、".join(name for _, name in LEGEND)),
        "credit": text((24, 670, 1232, 40), *((v, 8, SUB, False, url) for v, url in p["credit"]), alt="".join(v for v, _ in p["credit"])),
        "version": card((932, 642, 324, 22), "地図の版", None, 8),
        "how": text((left, top - 42, width, 36), ("点を押すと、その場所の値が出ます。何も無い所を押すと、全体に戻ります。", 9, SUB, False), alt="使い方"),
        "place": card((left, top, width, 72), "場所", "選んだ場所", 12),
        "ratio": card((left, top + 74, width, 84), ratio, "南に開いた家 ÷ 北に開いた家" + p["who"], 32),
    }
    rows = ((f"{ratio}の95%区間", "95%区間"), (count, "数えた家" + p["who"]), (other, other_label), ("道が北の家と南の家で平均した南北比", "道が北の家と南の家で平均した南北比"), ("道の力", "道の力(1倍より大きければ、道の側に開く)"))
    v |= {f"row{i}": card((left, top + 164 + i * 59, width, 57), m, label, 14) for i, (m, label) in enumerate(rows)}
    if p["region"] == "world":
        v["country"] = visual("slicer", (left, 50, width, 80), {"Values": show("country_ja", kind="Column")}, {
            "data": props(mode="Dropdown"), "header": props(show=True, text="国や地域で絞る", textSize=9, fontColor=color(SUB)), "selection": props(singleSelect=True), "general": props(selfFilterEnabled=True)}, alt="国や地域を選ぶ")
    return v


def write(path, body, schema):
    f = OUT / path
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text(json.dumps({"$schema": f"{SCHEMA}/{schema}/schema.json"} | body, ensure_ascii=False, indent=2) + "\n")


shutil.rmtree(OUT, ignore_errors=True)
write("definition.pbir", {"version": "4.0", "datasetReference": {"byConnection": {"connectionString": "semanticmodelid={{minami_cells.SemanticModel}}"}}}, "definitionProperties/2.0.0")
write("definition/version.json", {"version": "2.0.0"}, "definition/versionMetadata/1.0.0")
write("definition/report.json", {"themeCollection": {}, "settings": {"useStylableVisualContainerHeader": True, "exportDataMode": "AllowSummarized", "defaultDrillFilterOtherVisuals": True, "useEnhancedTooltips": True},
                                 "objects": {"outspacePane": props(visible=False)}}, "definition/report/3.3.0")
write("definition/pages/pages.json", {"pageOrder": list(PAGES), "activePageName": next(iter(PAGES))}, "definition/pagesMetadata/1.1.0")
for name, p in PAGES.items():
    write(f"definition/pages/{name}/page.json", {"name": name, "displayName": p["tab"], "displayOption": "FitToPage", "width": 1280, "height": 720,
                                                 "filterConfig": {"filters": [only(name, "region", p["region"]), only(name, "source", p["map_source"]), only(name, "enough", True)]}}, "definition/page/2.1.0")
    for i, (k, v) in enumerate(page(p).items()):
        v["position"] |= {"z": i, "tabOrder": i}
        write(f"definition/pages/{name}/visuals/{k}/visual.json", {"name": f"{name}_{k}"} | v, "definition/visualContainer/2.9.0")
(OUT / ".platform").write_text(json.dumps({
    "$schema": "https://developer.microsoft.com/json-schemas/fabric/gitIntegration/platformProperties/2.0.0/schema.json",
    "metadata": {"type": "Report", "displayName": "minami_map"},
    "config": {"version": "2.0", "logicalId": "00000000-0000-0000-0000-000000000000"}}, indent=2) + "\n")
