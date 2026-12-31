"""記事、README.md、結果の数字を1つずつ書き換えた写しで、check_article.py が失敗するかを確かめる"""
import re
import runpy
from pathlib import Path

import pytest

check = runpy.run_path(str(Path(__file__).parents[1] / "tools/check_article.py"))
bad_text, DOCS, ART, TOP, RES = (check[k] for k in ("bad_text", "DOCS", "ART", "TOP", "RES"))


@pytest.mark.parametrize("doc", [ART, TOP, RES])
def test_every_number_is_checked(doc):
    """どの数字も、最後の桁を1つ変えれば失敗する。見逃してよいのは、NOT_RESULT に理由を書いた所だけ"""
    text = DOCS[doc]
    assert bad_text(doc, text) == []
    missed = [m for m in re.finditer(r"\d+", text) if not bad_text(doc, text[:m.end() - 1] + str((int(m[0][-1]) + 1) % 10) + text[m.end():])]
    allowed = [m.span() for pattern in check["NOT_RESULT"].values() for m in re.finditer(pattern, text, re.M)]
    assert [f"{text.count(chr(10), 0, m.start()) + 1}行目: {text[max(0, m.start() - 15):m.end() + 10]!r}" for m in missed if not any(a <= m.start() and m.end() <= b for a, b in allowed)] == []


@pytest.mark.parametrize("old, new", [
    ("232区画では1.70倍と1.60倍", "232区画では1.60倍と1.70倍"),
    ("| 931 |", "| 913 |"),
    ("米軍基地の中は1.04〜1.10倍", "米軍基地の中は1.07〜1.10倍"),
    ("| 0.96(0.92〜0.99) |", "| 0.96(0.92〜0.98) |"),
    ("| 300 | 98% | 98% | 32% | 18% |", "| 300 | 98% | 98% | 18% | 32% |"),
    ("46か国は両方とも1倍より下", "45か国は両方とも1倍より下"),
])
def test_result_rejects_wrong_values(old, new):
    """ほかの所にある正しい数字と入れ替えても、結果の文書の誤りを見つける"""
    assert DOCS[RES].count(old) == 1
    assert bad_text(RES, DOCS[RES].replace(old, new))


@pytest.mark.parametrize("doc", [ART, TOP, RES])
def test_new_number_must_be_checked(doc):
    assert bad_text(doc, DOCS[doc] + "\n新しく足した値は7.89倍、棟数は12345\n")
