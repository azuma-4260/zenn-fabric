"""パイプラインの定義 fabric/minami.DataPipeline/pipeline-content.json を作る。ノートブックとワークスペースの ID は fx.py deploy が埋める"""
import json
from pathlib import Path

PARAMS = {
    "region": ("kagawa", "結果に付ける名前"),
    "bbox": ("133.45,34.00,134.45,34.60", "西,南,東,北。空なら全部"),
    "release": ("2026-12-16.0", "Overture の版"),
    "maps": ("gsi,overture", "使う地図"),
    "extra": ("no", "yes なら、全国の国土地理院と全世界の Overture が済んだ後の追加検証も動かす"),
    "min_ns": ("0", "南か北に開いた建物がこれより少ない区画は、道を探さない"),
    "big_from": ("", "この面積(m2)以上の建物を、四角い建物も含めて区画ごとに数える。空なら数えない"),
}


def ref(k):
    return {"value": {"value": f"@pipeline().parameters.{k}", "type": "Expression"}, "type": "string"}


def notebook(name, book, params, after=None, **fixed):
    p = {k: ref(k) for k in params} | {k: {"value": v, "type": "string"} for k, v in fixed.items()}
    return {
        "name": name, "type": "TridentNotebook",
        "dependsOn": [{"activity": after, "dependencyConditions": ["Succeeded"]}] if after else [],
        "policy": {"timeout": "0.06:00:00", "retry": 0, "retryIntervalInSeconds": 60, "secureOutput": False, "secureInput": False},
        "typeProperties": {"notebookId": "{{" + book + ".Notebook}}", "workspaceId": "{{workspace}}", "parameters": p, "sessionTag": "minami"},
    }


def one_map(m, after=None):
    first = ["region", "bbox", "big_from"] + (["release"] if m == "overture" else [])
    return {
        "name": f"use_{m}", "type": "IfCondition",
        "dependsOn": [{"activity": after, "dependencyConditions": ["Succeeded"]}] if after else [],
        "typeProperties": {
            "expression": {"value": f"@contains(pipeline().parameters.maps, '{m}')", "type": "Expression"},
            "ifTrueActivities": [
                notebook(f"ingest_{m}", f"ingest_{m}", first),
                notebook(f"join_roads_{m}", "join_roads", ["region", "bbox", "release", "min_ns"], f"ingest_{m}", source=m),
                notebook(f"aggregate_{m}", "aggregate", ["region", "bbox"], f"join_roads_{m}", source=m),
            ],
        },
    }


# 試用版の F4 では Spark を同時に1本しか動かせない。2つの地図は順に処理し、sessionTag で全工程が1つのセッションを使い回す。
# 使い回さないと、前のノートブックの片付けが終わる前に次が始まり、HTTP 430 で断られる
JP, WORLD = {"region": "japan", "bbox": "", "source": "gsi"}, {"region": "world", "bbox": "", "source": "overture"}
steps = [("confirm_japan", "confirm", [], JP), ("bases", "bases", ["release"], JP), ("foreign", "foreign", [], JP), ("north_japan", "north", [], JP), ("north_world", "north", [], WORLD), ("confirm_world", "confirm", [], WORLD),
         ("countries_japan", "countries", [], JP), ("countries_world", "countries", [], WORLD)]
roofs = {
    "name": "use_roofs", "type": "IfCondition", "dependsOn": [{"activity": "use_overture", "dependencyConditions": ["Succeeded"]}],
    "typeProperties": {
        "expression": {"value": "@not(empty(pipeline().parameters.big_from))", "type": "Expression"},
        "ifTrueActivities": [notebook("roofs", "roofs", ["region", "bbox", "big_from"])],
    },
}
extra = {
    "name": "use_extra", "type": "IfCondition", "dependsOn": [{"activity": "use_roofs", "dependencyConditions": ["Succeeded"]}],
    "typeProperties": {
        "expression": {"value": "@equals(pipeline().parameters.extra, 'yes')", "type": "Expression"},
        "ifTrueActivities": [notebook(n, b, p, steps[i - 1][0] if i else None, **f) for i, (n, b, p, f) in enumerate(steps)],
    },
}
body = {"properties": {
    "activities": [one_map("gsi"), one_map("overture", "use_gsi"), roofs, extra],
    "parameters": {k: {"type": "string", "defaultValue": v} for k, (v, _) in PARAMS.items()},
}}
d = Path(__file__).parents[1] / "minami.DataPipeline"
d.mkdir(exist_ok=True)
(d / "pipeline-content.json").write_text(json.dumps(body, ensure_ascii=False, indent=2) + "\n")
(d / ".platform").write_text(json.dumps({
    "$schema": "https://developer.microsoft.com/json-schemas/fabric/gitIntegration/platformProperties/2.0.0/schema.json",
    "metadata": {"type": "DataPipeline", "displayName": "minami"},
    "config": {"version": "2.0", "logicalId": "00000000-0000-0000-0000-000000000000"}}, indent=2) + "\n")
