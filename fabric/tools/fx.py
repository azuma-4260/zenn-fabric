"""Fabric のワークスペースを手元から動かす。認証は `fab auth login` のものを使う。
uv run --with ms-fabric-cli python fabric/tools/fx.py 命令 ...

deploy 名前...             fabric/名前.Notebook などを取り込む(あれば更新)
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
import sys
import time
from pathlib import Path

import requests

WS = "61b96a79-5765-43b4-8894-ae27ff1bc0c9"
LH = "32256594-b56f-43f2-ab05-5c200f32cfc4"
API = f"https://api.fabric.microsoft.com/v1/workspaces/{WS}"
LAKE = f"https://onelake.dfs.fabric.microsoft.com/{WS}/{LH}"
ROOT = Path(os.environ.get("FX_ROOT", Path(__file__).parents[1]))
TYPES = {"Notebook": "notebook-content.py", "DataPipeline": "pipeline-content.json"}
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
    return {f"{i['displayName']}.{i['type']}": i["id"] for i in call("GET", f"{API}/items").json()["value"]}


def folder(name):
    return next(p for p in ROOT.glob(f"{name}.*") if p.suffix[1:] in TYPES)


def finish(r):
    while r.status_code == 202:
        time.sleep(1.5)
        s = call("GET", r.headers["Location"]).json()
        if s.get("status") in ("Succeeded", "Failed"):
            return s["status"] + (" " + json.dumps(s.get("error"), ensure_ascii=False) if s["status"] == "Failed" else "")
    return "Succeeded"


def deploy(names):
    have = items()
    for n in names:
        p = folder(n)
        kind = p.suffix[1:]
        body = (p / TYPES[kind]).read_text()
        for k, v in have.items():
            body = body.replace("{{" + k + "}}", v)
        parts = [{"path": TYPES[kind], "payload": base64.b64encode(body.encode()).decode(), "payloadType": "InlineBase64"}]
        d = {"definition": {"parts": parts} | ({"format": "fabricGitSource"} if kind == "Notebook" else {})}
        if p.name in have:
            r = call("POST", f"{API}/items/{have[p.name]}/updateDefinition", json=d)
        else:
            r = call("POST", f"{API}/items", json={"displayName": n, "type": kind} | d)
        print(p.name, finish(r))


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
    call("PUT", f"{LAKE}/{dst}?resource=file", "onelake")
    n = 8 << 20
    for i in range(0, len(b), n):
        call("PATCH", f"{LAKE}/{dst}?action=append&position={i}", "onelake", data=b[i:i + n])
    call("PATCH", f"{LAKE}/{dst}?action=flush&position={len(b)}", "onelake")


def get(src, dst):
    Path(dst).write_bytes(call("GET", f"{LAKE}/{src}", "onelake").content)


def ls(path):
    u = f"https://onelake.dfs.fabric.microsoft.com/{WS}?resource=filesystem&recursive=false&directory={LH}/{path}"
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
