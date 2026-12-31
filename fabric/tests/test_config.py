"""ワークスペースの ID を、設定ファイルのほかに書いていないことを確かめる"""
import re
from pathlib import Path

FABRIC = Path(__file__).parents[1]


def test_no_real_ids_in_definitions():
    """Fabric の画面から取り出したノートブックには、元のワークスペースの ID が入る。{{workspace}} と {{minami.Lakehouse}} に直す"""
    guid = re.compile(r"(?i)(?!0{8}-)[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}")
    files = [f for f in FABRIC.rglob("*") if f.suffix in (".py", ".json", ".tmdl", ".pbir", ".pbism") or f.name == ".platform"]
    assert len(files) > 40
    assert [f"{f.relative_to(FABRIC)}: {m}" for f in files for m in guid.findall(f.read_text())] == []
