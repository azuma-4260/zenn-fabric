"""新旧の集計や地図の版が混ざったら、公開する表を書き換えずに止まることを確かめる"""
import json
import re
import runpy
import shutil
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

FABRIC = Path(__file__).parents[1]
lib = runpy.run_path(str(FABRIC / "minami_lib.Notebook/notebook-content.py"))
tool = runpy.run_path(str(FABRIC / "tools/summarize.py"))
GSI, OSM = "etag-1", "2026-12-16.0"


def cells(y, countries):
    """400棟以上ある区画を、国ごとに3つ作る"""
    c = pd.DataFrame(np.random.default_rng(0).integers(100, 200, (3 * len(countries), 20)), columns=lib["COUNTS"])
    c = lib["cell_stats"](c.assign(cell_y=range(y, y + len(c)), cell_x=2700, block=0))
    return c.assign(lat=c.cell_y / 20, lon=135.0, country=np.repeat(countries, 3), country_ja=np.repeat(countries, 3), lat_band="N35", n_all=9000, n_house=8000, notched=0.5, enough=True)


def put(folder, region, source, table, d, **change):
    """ノートブックと同じ関数で CSV を書き出す"""
    run = {"source": source, "version": GSI if source == "gsi" else OSM, "min_ns": 400 if region == "world" else 0, "built": f"{region}-{source}-1"} | change
    lib["export"].__globals__.update(region=region, EXPORT=str(folder))
    lib["export"](d, table, run)


@pytest.fixture(scope="module")
def good(tmp_path_factory):
    p = tmp_path_factory.mktemp("export")
    any_table = pd.DataFrame({"a": ["NA", None], "ratio": [1.5, np.nan]})
    for region, source, countries in (("kagawa", "gsi", ["JPN"]), ("kagawa", "overture", ["JPN"]), ("japan", "gsi", ["JPN"]), ("world", "overture", ["JPN", "GBR"])):
        c = cells(700, countries)
        put(p, region, source, "cells", c)
        put(p, region, source, "group", lib["group_stats"](c))
        if region != "kagawa":
            put(p, region, source, "north", c[["cell_y", "cell_x", "country", "country_ja", "lat_band"]].assign(houses=900, n=300, south=0.95, sunny=0.95))
            put(p, region, source, "confirm", any_table)
            put(p, region, source, "thresholds", any_table)
            put(p, region, source, "latitude", any_table)
    for t in ("capitals", "foreign"):
        put(p, "japan", "gsi", t, any_table)
    for source in ("gsi", "overture"):
        put(p, "kagawa_roofs", source, "roofs", any_table.assign(big_from=1000.0))
    for t in ("bases", "bases_each"):
        put(p, "japan", "gsi", t, any_table, release=OSM)
    for t in ("borders", "borders_summary", "borders_counts", "borders_run", "countries", "north_countries"):
        put(p, "world", "overture", t, any_table)
    return p


@pytest.fixture
def work(good, tmp_path):
    """書き出した CSV の写しと、前の版の公開表がある置き場"""
    shutil.copytree(good, tmp_path / "export")
    (tmp_path / "results/gsi").mkdir(parents=True)
    (tmp_path / "results/gsi/japan_confirm.csv").write_text("old")
    return tmp_path / "export", tmp_path / "results"


def test_good_run_replaces_every_published_table(work):
    src, out = work
    tool["main"](src, out)
    made = {p.relative_to(out).as_posix() for p in out.rglob("*.csv")}
    # wide.py と outlines.py が作る表は、書き出した CSV からは作らない
    other = {"gsi/japan_density.csv", "overture/japan_density.csv", "overture/hungary_outlines.csv", "overture/world_countries_wide.csv", "overture/world_latitude_wide.csv",
             "gsi/japan_thresholds.csv", "overture/japan_thresholds.csv"}
    assert made == {p.relative_to(FABRIC / "results").as_posix() for p in (FABRIC / "results").rglob("*.csv")} - other
    assert (out / "gsi/japan_confirm.csv").read_text() == "a,ratio\nNA,1.5\n,\n", "印の列は公開せず、NA(ナミビア)は空欄にしない"
    assert set(pd.read_csv(out / "gsi/japan_group.csv").version) == {GSI}


def stale(name, **change):
    """name の CSV だけ、印が違う前の実行の結果が残っている"""
    def f(src):
        p = src / f"{name}.csv"
        pd.read_csv(p, keep_default_na=False).assign(**change).to_csv(p, index=False)
    return f


def part(name, f):
    """name の CSV を f で作り替える"""
    return lambda src: f(pd.read_csv(src / f"{name}.csv", keep_default_na=False)).to_csv(src / f"{name}.csv", index=False)


@pytest.mark.parametrize("spoil, name", [
    (part("japan_gsi_confirm", lambda d: d.assign(built=["japan-gsi-1", "japan-gsi-0"])), "japan_gsi_confirm.csv"),
    (part("world_overture_borders", lambda d: d[:0]), "world_overture_borders.csv"),
    (stale("world_overture_thresholds", built="world-overture-0"), "world_overture_thresholds.csv"),
    (stale("japan_gsi_foreign", source="overture"), "japan_gsi_foreign.csv"),
    (lambda src: (src / "world_overture_confirm.csv").unlink(), "world_overture_confirm.csv"),
    (lambda src: (src / "world_overture_borders_run.csv").unlink(), "world_overture_borders_run.csv"),
    (lambda src: (src / "japan_gsi_north.csv").unlink(), "japan_gsi_north.csv"),
    (stale("world_overture_countries", built="world-overture-0"), "world_overture_countries.csv"),
    (lambda src: (src / "world_overture_north_countries.csv").unlink(), "world_overture_north_countries.csv"),
    (lambda src: (src / "kagawa_roofs_gsi_roofs.csv").unlink(), "kagawa_roofs_gsi_roofs.csv"),
    (stale("kagawa_roofs_gsi_roofs", version="etag-0"), "kagawa_roofs_gsi_roofs.csv"),
    (stale("kagawa_roofs_overture_roofs", big_from=2000), "kagawa_roofs_overture_roofs.csv"),
    (stale("japan_gsi_confirm", version="etag-0"), "japan_gsi_confirm.csv"),
    (stale("japan_gsi_foreign", built="japan-gsi-0"), "japan_gsi_foreign.csv"),
    (stale("world_overture_borders", built="world-overture-0"), "world_overture_borders.csv"),
    (stale("world_overture_group", min_ns=0), "world_overture_group.csv"),
    (stale("world_overture_cells", region="japan"), "world_overture_cells.csv"),
    (stale("japan_gsi_bases", release="2026-11-19.0"), "japan_gsi_bases.csv"),
    (stale("japan_gsi_bases_each", min_ns=""), "japan_gsi_bases_each.csv"),
    (lambda src: [stale(f"kagawa_gsi_{t}", version="etag-0")(src) for t in ("cells", "group")], "kagawa_gsi_cells.csv"),
])
def test_mixed_runs_leave_published_tables_untouched(work, spoil, name):
    src, out = work
    spoil(src)
    with pytest.raises(SystemExit) as e:
        tool["main"](src, out)
    assert name in str(e.value)
    assert [(p.name, p.read_text()) for p in out.rglob("*.csv")] == [("japan_confirm.csv", "old")]


def test_failed_write_leaves_published_tables_untouched(work, monkeypatch):
    """公開する表を書いている途中で失敗したとき"""
    src, out = work
    to_csv, count = pd.DataFrame.to_csv, []

    def full(self, *a, **k):
        count.append(1)
        if len(count) > 10:
            raise OSError("空きが無い")
        return to_csv(self, *a, **k)
    monkeypatch.setattr(pd.DataFrame, "to_csv", full)
    with pytest.raises(OSError):
        tool["main"](src, out)
    assert [(p.name, p.read_text()) for p in out.rglob("*.csv")] == [("japan_confirm.csv", "old")]


def test_failed_export_leaves_the_last_csv(tmp_path):
    """Fabric で CSV を書いている途中で失敗したとき。書きかけの CSV は、印だけでは見分けられない"""
    class Bad:
        def __str__(self):
            raise OSError("切れた")
    put(tmp_path, "japan", "gsi", "confirm", pd.DataFrame({"a": [1, 2]}))
    before = (tmp_path / "japan_gsi_confirm.csv").read_text()
    with pytest.raises(OSError):
        put(tmp_path, "japan", "gsi", "confirm", pd.DataFrame({"a": [3, Bad()]}))
    assert (tmp_path / "japan_gsi_confirm.csv").read_text() == before


def test_csv_without_stamp_is_rejected(work):
    """印を付ける前のノートブックが書いた CSV は、どの実行のものか分からない"""
    src, out = work
    p = src / "japan_gsi_capitals.csv"
    pd.read_csv(p).drop(columns=["built", "min_ns"]).to_csv(p, index=False)
    with pytest.raises(SystemExit, match="japan_gsi_capitals.csv"):
        tool["main"](src, out)


class Table:
    """spark.table の代わり。条件に合う行から、選んだ列だけを返す"""

    def __init__(self, rows):
        self.rows = rows

    def where(self, text):
        want = dict(re.findall(r"(\w+) = '([^']*)'", text))
        return Table([r for r in self.rows if want.items() <= r.items()])

    def select(self, *k):
        return Table([{c: r[c] for c in k} for r in self.rows])

    def first(self):
        return type("Row", (dict,), {"asDict": lambda r: dict(r)})(self.rows[0]) if self.rows else None


def spark(**runs):
    """表の名前と、world の overture の印から作る。ほかの範囲と地図の行も、違う印で混ぜておく"""
    other = [{"region": r, "source": s, "version": "x", "min_ns": 9, "built": "x"} for r, s in (("japan", "overture"), ("world", "gsi"))]
    tables = {t: other + ([{"region": "world", "source": "overture", **run}] if run else []) for t, run in runs.items()}
    return type("S", (), {"table": staticmethod(lambda t: Table(tables[t]))})


def test_notebook_stops_when_maps_are_of_different_versions():
    """建物の表を新しい版に替えた後、道の表の保存で失敗した状態"""
    f = lib["version_of"]
    f.__globals__.update(region="world", spark=spark(stg_building={"version": "2"}, stg_road={"version": "1"}, no_road=None))
    with pytest.raises(ValueError, match="stg_road"):
        f("overture", "stg_building", "stg_road")
    assert f("overture", "stg_building", "no_road") == "2"


def test_notebook_stops_when_tables_come_from_different_runs():
    new, run_of = {"version": OSM, "min_ns": 400, "built": "2"}, lib["run_of"]
    run_of.__globals__.update(region="world", spark=spark(building=new, cell_stats=new))
    assert run_of("overture", "building", "cell_stats") == {"source": "overture"} | new
    for old in (new | {"built": "1"}, new | {"min_ns": 0}, new | {"version": "1"}, None):
        run_of.__globals__.update(spark=spark(building=new, cell_stats=old))
        with pytest.raises(ValueError, match="cell_stats"):
            run_of("overture", "building", "cell_stats")


@pytest.fixture
def server():
    """Range に応える置き場。2回目の要求から、大きさが同じ別の版に替わる"""
    class H(BaseHTTPRequestHandler):
        count = 0

        def do_GET(self):
            H.count += 1
            a, b = (int(v) for v in self.headers["Range"][6:].split("-"))
            body = (b"a" if H.count == 1 else b"b") * (b - a + 1)
            self.send_response(206)
            self.send_header("ETag", '"v1"' if H.count == 1 else '"v2"')
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *_):
            pass
    s = ThreadingHTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=s.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{s.server_port}/", H
    s.shutdown()


def test_download_stops_when_the_file_changes(server):
    url, h = server
    assert lib["fetch_part"](url, '"v1"', 0, 8) == b"a" * 8
    with pytest.raises(RuntimeError, match="v2"):
        lib["fetch_part"](url, '"v1"', 8, 8)
    assert h.count == 2, "版が替わったら、取り直さずに止める"


def test_pipeline_counts_roofs_only_when_asked():
    """面積の下限は取り込みにだけ渡る。roofs は、2つの地図の集計が済んでから、選んだ地図だけを数える"""
    top = json.loads((FABRIC / "minami.DataPipeline/pipeline-content.json").read_text())["properties"]
    assert top["parameters"]["big_from"]["defaultValue"] == ""
    assert [a["name"] for a in top["activities"]] == ["use_gsi", "use_overture", "use_roofs", "use_extra"]
    assert [[d["activity"] for d in a["dependsOn"]] for a in top["activities"]] == [[], ["use_gsi"], ["use_overture"], ["use_roofs"]]
    inner = {a["name"]: a["typeProperties"]["parameters"] for t in top["activities"] for a in t["typeProperties"]["ifTrueActivities"]}
    assert top["activities"][2]["typeProperties"]["expression"]["value"] == "@not(empty(pipeline().parameters.big_from))", "値を渡したときだけ動く"
    assert [a["typeProperties"]["notebookId"] for a in top["activities"][2]["typeProperties"]["ifTrueActivities"]] == ["{{roofs.Notebook}}"]
    value = "@pipeline().parameters.big_from"
    assert {k for k, p in inner.items() if p.get("big_from", {}).get("value", {}).get("value") == value} == {"ingest_gsi", "ingest_overture"}
    assert inner["roofs"]["maps"]["value"]["value"] == "@pipeline().parameters.maps", "選んでいない地図の、前の結果を数えない"


def test_pipeline_makes_every_file_to_publish():
    """手順どおりに動かせば、公開に要る CSV がそろう。国境の表と、条件を変えた表は、borders と thresholds を別に動かして作る"""
    top = json.loads((FABRIC / "minami.DataPipeline/pipeline-content.json").read_text())["properties"]["activities"]
    steps = next(a for a in top if a["name"] == "use_extra")["typeProperties"]["ifTrueActivities"]
    runs = {(a["typeProperties"]["notebookId"], *(a["typeProperties"]["parameters"][k]["value"] for k in ("region", "source"))) for a in steps}
    jp, world = ("japan", "gsi"), ("world", "overture")
    assert runs == {(f"{{{{{n}.Notebook}}}}", *r) for n, r in (("confirm", jp), ("bases", jp), ("foreign", jp), ("north", jp), ("north", world), ("confirm", world), ("countries", jp), ("countries", world))}
    # Spark は同時に1本しか動かせないので、1つずつ順に動かす
    assert [[d["activity"] for d in a["dependsOn"]] for a in steps] == [[]] + [[a["name"]] for a in steps[:-1]]
