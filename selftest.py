"""构建前功能自测（隔离在临时目录，不触碰用户真实配置）。"""
import json
import sys
import tempfile
import threading
import time
import urllib.request
import urllib.error
import urllib.parse
from pathlib import Path

from _paths import SRC as ROOT
sys.path.insert(0, str(ROOT))

from launcher import settings as cfg, engines as engm, workbuddy as wb, api  # noqa: E402

def check(cond, msg):
    if not cond:
        raise AssertionError(msg)
    print("PASS:", msg)

# 1. 更新源解析
check(engm.repo_of({}) == "jesdga95/basalt", "默认更新源为上游")
check(engm.repo_of({"engine_repo": "KurrynDev13/Basalt-Ada"}) == "KurrynDev13/Basalt-Ada", "Ada 更新源可用")
check(engm.repo_of({"engine_repo": "bad repo/$$"}) == "jesdga95/basalt", "非法仓库名回退上游")
check(engm.valid_repo("owner/repo-1.2_3"), "合法仓库名校验通过")
check(not engm.valid_repo("https://github.com/a/b"), "URL 形式被拒绝")

# 2. 设置默认值
s = cfg.load()
check("engine_repo" in s and s["engine_repo"] == "jesdga95/basalt", "settings.json 默认含 engine_repo")

# 3. WorkBuddy 预览与写入（完全隔离到临时目录）
with tempfile.TemporaryDirectory() as td:
    tmp = Path(td)
    model = tmp / "Qwen4-35B-A3B-NVFP4.basalt"
    model.write_bytes(b"dummy")
    target = tmp / "wb" / "models.json"
    orig = wb.workbuddy_config_path
    wb.workbuddy_config_path = lambda: target
    try:
        ok, err, info = wb.preview(s, str(model))
        check(ok and info["entry"]["id"] == "Qwen4-35B-A3B-NVFP4", "预览条目 alias 与模型文件名一致")
        check(info["entry"]["url"] == "http://127.0.0.1:8080/v1", "预览地址为本地 OpenAI 接口")
        check("engine_repo" in info["preset"], "预设包含 engine_repo")

        ok, msg, info = wb.configure(s, str(model))
        check(ok and target.is_file(), "首次写入 models.json 成功")
        data = json.loads(target.read_text(encoding="utf-8"))
        check(len(data["models"]) == 1 and data["models"][0]["id"] == "Qwen4-35B-A3B-NVFP4", "新建 models 列表正确")

        ok, msg, info = wb.configure(s, str(model))
        check(any(target.name + ".bak-" in p.name for p in target.parent.iterdir()), "覆盖写入前生成备份")
        data = json.loads(target.read_text(encoding="utf-8"))
        check(ok and len(data["models"]) == 1, "重复配置不产生重复条目")

        # 数组形态
        arr = tmp / "arr" / "models.json"
        arr.parent.mkdir()
        arr.write_text(json.dumps([{"id": "keep", "name": "keep"}]), encoding="utf-8")
        wb.workbuddy_config_path = lambda: arr
        ok, msg, info = wb.configure(s, str(model))
        data = json.loads(arr.read_text(encoding="utf-8"))
        check(ok and len(data) == 2 and data[0]["id"] == "keep", "数组形态兼容并保留原条目")

        # availableModels 形态
        avail = tmp / "avail" / "models.json"
        avail.parent.mkdir()
        avail.write_text(json.dumps({"models": [], "availableModels": ["a"]}), encoding="utf-8")
        wb.workbuddy_config_path = lambda: avail
        ok, msg, info = wb.configure(s, str(model))
        data = json.loads(avail.read_text(encoding="utf-8"))
        check(ok and "Qwen4-35B-A3B-NVFP4" in data["availableModels"], "availableModels 同步更新")
    finally:
        wb.workbuddy_config_path = orig

# 4. HTTP API 路由
port = 18999
threading.Thread(target=api.serve, args=("127.0.0.1", port), daemon=True).start()
for _ in range(50):
    try:
        urllib.request.urlopen(f"http://127.0.0.1:{port}/api/engines", timeout=1).close()
        break
    except Exception:
        time.sleep(0.1)

def get(path):
    with urllib.request.urlopen(f"http://127.0.0.1:{port}{path}", timeout=5) as r:
        return json.loads(r.read().decode("utf-8"))

def post(path, payload):
    req = urllib.request.Request(f"http://127.0.0.1:{port}{path}",
                                 data=json.dumps(payload).encode("utf-8"),
                                 headers={"Content-Type": "application/json"}, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=5) as r:
            return r.status, json.loads(r.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read().decode("utf-8"))

d = get("/api/engines")
check(d["ok"] and any(r["repo"] == "KurrynDev13/Basalt-Ada" for r in d["repos"]), "/api/engines 返回 Ada 预设")
check(d["repo"] == "jesdga95/basalt", "/api/engines 返回当前更新源")

with tempfile.TemporaryDirectory() as td:
    model = Path(td) / "Qwen4-35B-A3B-NVFP4.basalt"
    model.write_bytes(b"dummy")
    prev = get("/api/workbuddy/preview?model=" + urllib.parse.quote(str(model)))
    check(prev["ok"] and prev["entry"]["id"] == "Qwen4-35B-A3B-NVFP4", "/api/workbuddy/preview 正常")

code, body = post("/api/settings", {"settings": {"engine_repo": "bad repo/$$"}})
check(code == 400 and "owner/repo" in body["error"], "非法 engine_repo 被 400 拒绝")

code, body = post("/api/settings", {"settings": {"engine_repo": "KurrynDev13/Basalt-Ada"}})
check(code == 200 and body["settings"]["engine_repo"] == "KurrynDev13/Basalt-Ada", "切换 Ada 更新源写入成功")

code, body = post("/api/settings", {"settings": {"engine_repo": "jesdga95/basalt"}})
check(code == 200 and body["settings"]["engine_repo"] == "jesdga95/basalt", "恢复默认更新源成功")

print("ALL SELFTESTS PASSED")
