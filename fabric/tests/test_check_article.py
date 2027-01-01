"""記事、README.md、結果の数字を1つずつ書き換えた写しで、check_article.py が失敗するかを確かめる"""
import contextlib
import io
import re
import runpy
import subprocess
from pathlib import Path

import pytest

check = runpy.run_path(str(Path(__file__).parents[1] / "tools/check_article.py"))
bad_text, DOCS, ART, TOP, RES = (check[k] for k in ("bad_text", "DOCS", "ART", "TOP", "RES"))
# 書き換えを見逃してよい所。check_article.py の NOT_RESULT が広がったら失敗するように、読み込まずにここでも書く
MAY_MISS = re.compile(r"""
    \]\([^)\s、。]*\)               # リンク先と画像の場所
    | https?://[A-Za-z0-9_./#%?=&~:+-]+ # URL
    | issue\ \#\d+                # issue の番号
    | ^\#\#\ [1-9]\.(?=\ )        # 節の見出しの番号
    | (?<!\d)[1-9]節              # 節を指す言葉
    | ^(?:\|\ )?[1-9]\.(?=\ )     # 箇条書きの番号
""", re.M | re.X)


@pytest.mark.parametrize("part", [0, 1, 2])
@pytest.mark.parametrize("doc", [ART, TOP, RES])
def test_every_number_is_checked(doc, part):
    """どの数字の、どの桁を1つ増やしても減らしても失敗する。見逃してよいのは MAY_MISS の所だけ。
    時間がかかるので、数字を3つに分けて、別々に動かせるようにする"""
    text = DOCS[doc]
    assert bad_text(doc, text) == []
    skip = {i for m in MAY_MISS.finditer(text) for i in range(*m.span())}
    missed = [(i, new) for i, c in enumerate(text) if i % 3 == part and c in "0123456789" and i not in skip for new in (str((int(c) + 1) % 10), str((int(c) - 1) % 10)) if not bad_text(doc, text[:i] + new + text[i + 1:])]
    assert [f"{text.count(chr(10), 0, i) + 1}行目: {text[max(0, i - 15):i]}[{text[i]}→{new}]{text[i + 1:i + 10]}" for i, new in missed] == []


@pytest.mark.parametrize("doc, old, new", [
    (RES, "232区画では1.70倍と1.60倍", "232区画では1.60倍と1.70倍"),
    (RES, "| 931 |", "| 913 |"),
    (RES, "| 300 | 98% | 98% | 32% | 27% | 18% |", "| 300 | 98% | 98% | 18% | 27% | 32% |"),
    (RES, "46か国は両方とも1倍より下", "45か国は両方とも1倍より下"),
    (RES, "国境から20km以内の家は539万棟", "国境から10km以内の家は539万棟"),
    (RES, "| 緯度 | 日本 | 同じ緯度のほかの国 |", "| 緯度 | 同じ緯度のほかの国 | 日本 |"),
    (RES, "| | 本物の国境 | 偽の国境 |", "| | 偽の国境 | 本物の国境 |"),
    (RES, "| | 外国人10%以上 | 同じ市区町村の5%未満 |", "| | 同じ市区町村の5%未満 | 外国人10%以上 |"),
    (RES, "その97%で南が北より多い", "その97%で北が南より多い"),
    (RES, "米軍基地の中の931棟", "自衛隊の施設の中の931棟"),
    (RES, "米軍基地(31施設)で0.64倍(0.53〜0.71)、自衛隊の施設(169施設)で0.57倍(0.47〜0.69)", "米軍基地(169施設)で0.57倍(0.47〜0.69)、自衛隊の施設(31施設)で0.64倍(0.53〜0.71)"),
    (RES, "どれも95%区間が1倍をまたぐので", "どれも95%区間が1倍より上なので"),
    (ART, "米軍で周りの0.64倍、自衛隊で0.57倍", "自衛隊で周りの0.64倍、米軍で0.57倍"),
    (RES, "全部の家で2組、道が東か西の家だけで23組", "全部の家で23組、道が東か西の家だけで2組"),
    (RES, "。升目を単位にすると、全部の家の比の比は", "。市区町村を単位にすると、全部の家の比の比は"),
    (ART, "区間は1倍をまたぐので、差があるとは言い切れません", "区間は1倍より小さいので、差があります"),
    (RES, "※道が北か南の家だけ", "※道が東か西の家だけ"),
    (TOP, "日本の家は道の側に(33%対20%)、イギリスの家は", "イギリスの家は道の側に(33%対20%)、日本の家は"),
    (ART, "| 国 | 道の側に開いた家 | 道の反対側に開いた家 |", "| 国 | 道の反対側に開いた家 | 道の側に開いた家 |"),
    (ART, "| 選んだ軒数 | 日本 | 海外の北半球 |", "| 選んだ軒数 | 海外の北半球 | 日本 |"),
    (ART, "国土地理院で1.04倍(0.96〜1.20)、OpenStreetMap で0.96倍(0.88〜1.11)", "OpenStreetMap で1.04倍(0.96〜1.20)、国土地理院で0.96倍(0.88〜1.11)"),
    (ART, "国土地理院の値は OpenStreetMap の1.08倍", "OpenStreetMap の値は国土地理院の1.08倍"),
    (ART, "| 海外の北半球 | うち北緯30〜45度 |", "| うち北緯30〜45度 | 海外の北半球 |"),
    (ART, "南か北に開いた家が400棟以上ある1,590区画", "東か西に開いた家が400棟以上ある1,590区画"),
    (ART, "国土地理院と OpenStreetMap の両方で400棟以上", "国土地理院で400棟以上"),
    (ART, "欠けのある建物の数が近い", "建物の数が近い"),
    (ART, "9割以上当たる区画は73%でした", "9割以上当たる区画は98%でした"),
    (TOP, "日本で9割以上当たる区画は73%", "海外の北半球で9割以上当たる区画は73%"),
    (ART, "| 国 | 南北比 | 東西比 |", "| 国 | 東西比 | 南北比 |"),
    (ART, "スロバキア(2.66倍と1.07倍)", "スロバキア(1.07倍と2.66倍)"),
    (ART, "道が北にある家は4.65倍、東は3.77倍", "道が北にある家は3.77倍、東は4.65倍"),
    (ART, "ザンビアでは、西への偏りのほうが", "ジンバブエでは、西への偏りのほうが"),
    (ART, "マラウイも同じですが、差が小さく、95%区間ではどちらとも言えません", "マラウイも同じで、95%区間でもそう言えます"),
    (ART, "こちらは、道が北か南にある家だけで", "こちらは、道が東か西にある家だけで"),
    (ART, "多くなりました。ただし、95%区間は1倍をまたぐ", "多くなりました。95%区間も1倍より小さい"),
    (RES, "OpenStreetMap では95%区間の全体が1倍より小さい", "OpenStreetMap では95%区間の全体が1倍より大きい"),
    (RES, "まとまりが10に満たない国(韓国、", "まとまりが10に満たない国(日本、"),
    (RES, "3か国のうちザンビアだけ", "3か国のうちマラウイだけ"),
    (RES, "1倍より上にあるのは45、下にあるのは11", "1倍より上にあるのは11、下にあるのは45"),
    (ART, "| 建物の面積 | 国土地理院(4,451区画) | OpenStreetMap(1,590区画) |", "| 建物の面積 | OpenStreetMap(1,590区画) | 国土地理院(4,451区画) |"),
    (ART, "300〜1,000㎡では、国土地理院の95%区間が1倍をまたぎ", "300〜1,000㎡では、国土地理院の95%区間が1倍を下回り"),
    (ART, "となり、どちらも北に開いた建物", "となり、どちらも南に開いた建物"),
    (ART, "残りの2,867区画では1.22倍", "残りの1,584区画では1.22倍"),
    (ART, "国土地理院の同じ4,451区画で変えて", "OpenStreetMap の同じ4,451区画で変えて"),
    (ART, "北東や南西など方角の境目から15度以内", "東西南北から15度以内"),
    (ART, "下見の区画も含めた国土地理院の4,451区画", "下見の区画も含めた OpenStreetMap の4,451区画"),
    (ART, "1.50倍から1.65倍に上がりました", "1.50倍から1.65倍に下がりました"),
    (RES, "で、95%区間が1倍をまたぐ。OpenStreetMap では0.78倍", "で、区間の全体が1倍より小さい。OpenStreetMap では0.78倍"),
    (RES, "建物が400棟以上ある約100km四方", "建物が400棟未満の約100km四方"),
    (RES, "300㎡以下の建物より南北比が小さい", "300㎡以下の建物より南北比が大きい"),
    (RES, "1倍を下回るのは、国土地理院で19、OpenStreetMap で25", "1倍を下回るのは、国土地理院で25、OpenStreetMap で19"),
    (RES, "国土地理院の地図で道が北にある家は、12m", "OpenStreetMap の地図で道が北にある家は、12m"),
    (TOP, "300〜1,000㎡の建物に限ると0.96倍で、南への偏りは見えない", "300〜1,000㎡の建物に限ると0.96倍で、南への偏りが強い"),
    (ART, "| 区画の南西の角 | 国土地理院 | OpenStreetMap |", "| 区画の南西の角 | OpenStreetMap | 国土地理院 |"),
    (ART, "国土地理院の8,543棟に対して5,468棟", "国土地理院の5,468棟に対して8,543棟"),
    (ART, "| 輪郭の頂点の平均(下見) | 1.43〜1.49倍 |", "| 輪郭の頂点の平均(下見) | 0.97〜1.01倍 |"),
    (RES, "国土地理院の4,219区画(下見に重なる区画を除く)", "OpenStreetMap の4,219区画(下見に重なる区画を除く)"),
])
def test_rejects_swapped_meaning(doc, old, new):
    """数字がほかの所では正しくても、値、見出し、主語の取り違えを見つける"""
    assert DOCS[doc].count(old) == 1
    assert bad_text(doc, DOCS[doc].replace(old, new))


@pytest.mark.parametrize("label", ["| 南北比の差 |", "| その周り1.5km |"])
def test_rejects_swapped_rows(label):
    """同じ名前の行が2つあるとき、入れ替わりを見つける"""
    one, two = (line for line in DOCS[RES].split("\n") if line.startswith(label))
    assert bad_text(RES, DOCS[RES].replace(one, "\0").replace(two, one).replace("\0", two))


@pytest.mark.parametrize("doc", [ART, TOP, RES])
def test_new_number_must_be_checked(doc):
    assert bad_text(doc, DOCS[doc] + "\n新しく足した値は7.89倍、棟数は12345\n")
    assert bad_text(doc, DOCS[doc] + "\n参照先は https://example.com/、南北比は7.89倍\n")


@pytest.mark.parametrize("source, cell, limit, move", [("overture", (665, 2611), None, None), ("overture", (713, 2802), "road12", ("N_X", "N_S")), ("gsi", (686, 2680), "fill85", ("S_E", "S_W"))])
def test_rejects_broken_thresholds(source, cell, limit, move):
    """条件別の棟数から区画が1つ欠けても、条件を絞ったのに増えた棟数が混ざっても見つける"""
    tables, t = check["bad_tables"].__globals__["th_counts"], check["th_counts"][source]
    at = (t.cell_y == cell[0]) & (t.cell_x == cell[1])
    bad = t[~at] if move is None else t.copy()
    if move:
        row = bad.index[at & (bad.limit == limit)][0]
        now = check[{"gsi": "gsi_counts", "overture": "osm_counts"}[source]].loc[cell, move[1]]
        bad.loc[row, move[0]] -= now + 1 - bad.loc[row, move[1]]
        bad.loc[row, move[1]] = now + 1
    try:
        tables[source] = bad
        assert any(s.startswith(f"{source}/japan_thresholds_counts.csv") for s in check["bad_tables"]())
    finally:
        tables[source] = t


def test_rejects_roofs_of_another_size(monkeypatch):
    monkeypatch.setitem(check["bad_tables"].__globals__, "roofs_osm", check["roofs_osm"].assign(big_from=2000))
    assert any(s.startswith("overture/kagawa_roofs.csv") for s in check["bad_tables"]())


@pytest.mark.parametrize("lat, lon, want", [(None, None, None), ("34.9", "140.9", "分からない")])
def test_python_in_the_article_prints_what_is_written(monkeypatch, lat, lon, want):
    """記事に載せた Python を動かすと、記事に書いた出力になる。公開した表は、GitHub の代わりに手元から読む"""
    code, out = re.search(r"```python\n(import csv.*?)```\n\n```text\n(.*?)```", DOCS[ART], re.S).groups()
    if want:
        code = code.replace("34.3428", lat).replace("134.0466", lon)
    root = "https://raw.githubusercontent.com/azuma-4260/zenn-fabric/main/"
    monkeypatch.setattr("urllib.request.urlopen", lambda url: open(url.replace(root, f"{check['ROOT']}/"), "rb"))
    with contextlib.redirect_stdout(io.StringIO()) as got:
        exec(code, {})
    assert want in got.getvalue() if want else got.getvalue() == out


def test_readme_fetches_every_file_to_publish():
    """手順書の命令が取る CSV と、summarize.py が要る CSV が同じ"""
    runs = runpy.run_path(str(check["ROOT"] / "fabric/tools/summarize.py"))["RUNS"]
    names = re.search(r"for f in (.*?); do", DOCS["fabric/README.md"], re.S)[1]
    got = subprocess.run(["bash", "-c", f"echo {names}"], capture_output=True, text=True, check=True).stdout.split()
    assert sorted(got) == sorted(f"{region}_{source}_{t}" for region, source, _, tables in runs for t in tables)
