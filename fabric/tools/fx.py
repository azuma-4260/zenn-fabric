"""Fabric のワークスペースを手元から動かす。認証は `fab auth login` のものを使う。
uv run --with ms-fabric-cli python fabric/tools/fx.py 命令 ...
ワークスペースの ID は、リポジトリ直下の config.local.toml(無ければ config.toml)から読む。

deploy 名前...             fabric/名前.Notebook などを取り込む(あれば更新)。並べた順に取り込むので、
                           レポートは、使う表定義の後に書く
run 名前 [キー=値 ...]     動かして終わるまで待つ。最後に状態と秒数を出す(最大 FX_WAIT 秒、既定50)
wait 名前 実行ID           続きを待つ
put 手元 Files/...         レイクハウスへ置く
get Files/... 手元         レイクハウスから取る
ls Files/...               一覧
"""
import base64
import contextlib
import io
import json
import os
import re
import sys
import time
import tomllib
from pathlib import Path

import requests

REPO = Path(__file__).parents[2]


def workspace():
    """ワークスペースの ID。自分用の config.local.toml があればそれを、無ければ config.toml を読む"""
    p = next(p for p in (REPO / "config.local.toml", REPO / "config.toml") if p.exists())
    v = tomllib.loads(p.read_text())["fabric"]["workspace"]["id"]
    if not re.fullmatch(r"[0-9a-f]{8}(-[0-9a-f]{4}){3}-[0-9a-f]{12}", v, re.I):
        sys.exit(f"{p}: ワークスペースの ID が無い。config.toml を config.local.toml に写し、id を自分の ID に替える")
    return v


WS = workspace()
API = f"https://api.fabric.microsoft.com/v1/workspaces/{WS}"
PBI = f"https://api.powerbi.com/v1.0/myorg/groups/{WS}"
LAKE = f"https://onelake.dfs.fabric.microsoft.com/{WS}"
ROOT = Path(os.environ.get("FX_ROOT", Path(__file__).parents[1]))
# 取り込める種類と、定義の書式の名前
TYPES = {"Notebook": "fabricGitSource", "DataPipeline": None, "SemanticModel": "TMDL", "Report": "PBIR"}
_tok = {}


def head(kind="fabric"):
    if kind not in _tok:
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            from fabric_cli.core import fab_constant as c
            from fabric_cli.core.fab_auth import FabAuth
            _tok[kind] = FabAuth().get_access_token(c.SCOPE_FABRIC_DEFAULT if kind == "fabric" else c.SCOPE_ONELAKE_DEFAULT)
    return {"Authorization": f"Bearer {_tok[kind]}"}


def call(method, url, kind="fabric", ok=(200, 201, 202), **kw):
    r = requests.request(method, url, headers=head(kind) | kw.pop("headers", {}), timeout=60, **kw)
    if r.status_code not in ok:
        sys.exit(f"{method} {url.split('?')[0]} -> {r.status_code} {r.text[:800]}")
    return r


def items():
    out, url = {}, f"{API}/items"
    while url:
        page = call("GET", url).json()
        out |= {f"{i['displayName']}.{i['type']}": i["id"] for i in page["value"]}
        url = page.get("continuationUri")
    return out


def lakehouse():
    return items().get("minami.Lakehouse") or sys.exit("ワークスペースにレイクハウス minami が無い")


def folder(name):
    return next(p for p in ROOT.glob(f"{name}.*") if p.suffix[1:] in TYPES)


def poll(url, busy, limit=300):
    """状態が busy のどれでもなくなるまで待って返す"""
    end = time.time() + limit
    while True:
        time.sleep(1.5)
        s = call("GET", url).json()
        if s.get("status") not in busy:
            return s
        if time.time() > end:
            sys.exit(f"{limit}秒待っても終わらない: {s['status']}")


def finish(r):
    if r.status_code != 202:
        return "Succeeded"
    s = poll(r.headers["Location"], ("NotStarted", "Running"))
    return s["status"] if s.get("status") == "Succeeded" else f"{s.get('status')} {json.dumps(s.get('error'), ensure_ascii=False)}"


def load(model):
    """表定義にレイクハウスの表を読み込ませる。配置しただけでは、列もメジャーも問い合わせに使えない"""
    r = call("POST", f"{PBI}/datasets/{model}/refreshes", json={"type": "full"})
    s = poll(r.headers["Location"], ("Unknown", "NotStarted", "InProgress"))
    return "Succeeded" if s.get("status") == "Completed" else f"{s.get('status')} {json.dumps(s.get('messages'), ensure_ascii=False)}"


def deploy(names):
    for n in names:
        p, have = folder(n), items()  # 直前に作ったものの ID も埋めるので、毎回読み直す
        kind, ids, parts = p.suffix[1:], have | {"workspace": WS}, []
        for f in sorted(f for f in p.rglob("*") if f.is_file() and not any(k[0] in "._" for k in f.relative_to(p).parts)):
            body = f.read_text()
            for k, v in ids.items():
                body = body.replace("{{" + k + "}}", v)
            if lost := re.search(r"\{\{[\w.]+\}\}", body):
                sys.exit(f"{f}: {lost[0]} がワークスペースに無い。先に取り込む")
            parts.append({"path": f.relative_to(p).as_posix(), "payload": base64.b64encode(body.encode()).decode(), "payloadType": "InlineBase64"})
        d = {"definition": {"parts": parts} | ({"format": TYPES[kind]} if TYPES[kind] else {})}
        if p.name in have:
            r = call("POST", f"{API}/items/{have[p.name]}/updateDefinition", json=d)
        else:
            r = call("POST", f"{API}/items", json={"displayName": n, "type": kind} | d)
        end = finish(r)
        if end == "Succeeded" and kind == "SemanticModel":
            end = load(items()[p.name])
        print(p.name, end)
        if end != "Succeeded":
            sys.exit(1)


def wait(name, job, limit=None):
    p = folder(name)
    url = f"{API}/items/{items()[p.name]}/jobs/instances/{job}"
    end = time.time() + float(limit or os.environ.get("FX_WAIT", 50))
    while True:
        s = call("GET", url).json()
        if s["status"] not in ("NotStarted", "InProgress") or time.time() > end:
            break
        time.sleep(3)
    print(s["status"], s.get("startTimeUtc"), s.get("endTimeUtc"), json.dumps(s["failureReason"], ensure_ascii=False)[:600] if s.get("failureReason") else "")
    return s["status"]


def run(name, params):
    p = folder(name)
    kind = p.suffix[1:]
    ps = dict(a.split("=", 1) for a in params)
    if kind == "Notebook":
        body, job = {"executionData": {"parameters": {k: {"value": v, "type": "string"} for k, v in ps.items()}}}, "RunNotebook"
    else:
        body, job = {"executionData": {"parameters": ps}}, "Pipeline"
    r = call("POST", f"{API}/items/{items()[p.name]}/jobs/instances?jobType={job}", json=body)
    i = r.headers["Location"].rstrip("/").split("/")[-1]
    print("job", i, flush=True)
    return wait(name, i)


def put(src, dst):
    b = Path(src).read_bytes()
    u = f"{LAKE}/{lakehouse()}/{dst}"
    call("PUT", f"{u}?resource=file", "onelake")
    n = 8 << 20
    for i in range(0, len(b), n):
        call("PATCH", f"{u}?action=append&position={i}", "onelake", data=b[i:i + n])
    call("PATCH", f"{u}?action=flush&position={len(b)}", "onelake")


def get(src, dst):
    Path(dst).write_bytes(call("GET", f"{LAKE}/{lakehouse()}/{src}", "onelake").content)


def ls(path):
    u = f"{LAKE}?resource=filesystem&recursive=false&directory={lakehouse()}/{path}"
    for x in call("GET", u, "onelake").json()["paths"]:
        print(x.get("contentLength", "0").rjust(12), x["name"].split("/", 1)[1])


if __name__ == "__main__":
    c, a = sys.argv[1], sys.argv[2:]
    if c == "deploy":
        deploy(a)
    elif c == "run":
        sys.exit(0 if run(a[0], a[1:]) == "Completed" else 1)
    elif c == "wait":
        sys.exit(0 if wait(*a) == "Completed" else 1)
    else:
        {"put": put, "get": get, "ls": ls}[c](*a)
