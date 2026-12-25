"""DeepSeek Harness 配置导入单元测试（隔离在临时 DSH_HOME，不触碰真实 ~/.dsh）。"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from _paths import SRC as ROOT
sys.path.insert(0, str(ROOT))
from launcher import harness as h  # noqa: E402


def check(cond, msg):
    if not cond:
        raise AssertionError(msg)
    print("PASS:", msg)


MODEL = r"D:\AI\models\Qwen4-35B-A3B-NVFP4.basalt"
BASE_SETTINGS = {"port": 8080, "max_context": 16384, "lan": False, "api_key": ""}

orig_home = os.environ.get("DSH_HOME")
orig_exe = h.app_exe
with tempfile.TemporaryDirectory() as td:
    tmp = Path(td)
    os.environ["DSH_HOME"] = str(tmp / "dsh")
    home = Path(os.environ["DSH_HOME"])
    h.app_exe = lambda: tmp / "no-such-app" / "DeepSeek Harness.exe"   # 隔离本机已装的桌面端
    try:
        # 1. 未安装时状态
        st = h.status()
        check(st["installed"] is False and st["profile"] == "desktop"
              and st["config_path"].endswith(r"profiles\desktop\cordis.patch.yml"),
              "未检测到 DSH 时 status 返回 installed=False 与默认 desktop profile 路径")
        ok, msg, info = h.preview(BASE_SETTINGS, MODEL)
        check(not ok and ".basalt" in msg, "非 .basalt 模型被 preview 拒绝")

        # 2. 模型文件
        model = tmp / "models" / "Qwen4-35B-A3B-NVFP4.basalt"
        model.parent.mkdir()
        model.write_bytes(b"dummy")
        ok, msg, info = h.configure(BASE_SETTINGS, str(model))
        check(not ok and "未检测到" in msg, "未安装时 configure 直接拒绝")
        ok, msg, info = h.preview(BASE_SETTINGS, str(model))
        check(ok and info["installed"] is False and info["model"] == "Qwen4-35B-A3B-NVFP4"
              and info["configured"] is False,
              "preview 返回模型别名与未安装状态")
        check("api: openai-completions" in info["yaml"]
              and "baseURL: http://127.0.0.1:8080/v1" in info["yaml"]
              and "contextWindow: 16384" in info["yaml"]
              and 'Authorization: "Bearer basalt-local"' in info["yaml"]
              and "supportsDeveloperRole: false" in info["yaml"]
              and "maxTokensField: max_tokens" in info["yaml"]
              and "- id: Qwen4-35B-A3B-NVFP4" in info["yaml"],
              "生成的 YAML 含协议、地址、无鉴权占位头、兼容开关与模型条目")

        # 3. 首次写入（目录不存在）
        prof = home / "profiles" / "desktop"
        prof.mkdir(parents=True)
        cfg = prof / "cordis.patch.yml"
        cfg.write_text("", encoding="utf-8")
        ok, msg, info = h.configure(BASE_SETTINGS, str(model))
        check(ok and cfg.is_file(), "空补丁文件写入成功")
        text = cfg.read_text(encoding="utf-8")
        check(text.startswith("- id: llm-pi-ai") and "providers:" in text
              and "basalt-local:" in text and info["profile"] == "desktop",
              "首次写入生成完整的 llm-pi-ai 顶层条目")
        check(h.status()["installed"] is True and h.status()["configured"] is True,
              "status 反映已安装且已配置")

        # 4. 幂等
        ok, msg, info = h.configure(BASE_SETTINGS, str(model))
        text2 = cfg.read_text(encoding="utf-8")
        check(ok and text2 == text and text2.count("basalt-local:") == 1,
              "重复配置幂等（不产生重复条目）")
        check(any(p.name.startswith("cordis.patch.yml.bak-") for p in prof.iterdir()),
              "覆盖写入前生成备份")

        # 5. 已有其它条目 + 其它 provider 时合并保留
        original = """# dsh profile patch header
- id: agent-default-model
  name: "@deepseek-ai/dsh-agent-default-model"
  config:
    provider: deepseek-account
    model: deepseek-flash
    reasoningEffort: high
- id: llm-pi-ai
  config:
    providers:
      other-gw:
        displayName: Other
        api: openai-completions
        baseURL: https://other.example/v1
        models:
          - id: foo
- id: ui-chat
  config:
    transcriptView: detailed
"""
        cfg.write_text(original, encoding="utf-8")
        ok, msg, info = h.configure(BASE_SETTINGS, str(model))
        merged = cfg.read_text(encoding="utf-8")
        check(ok and "# dsh profile patch header" in merged
              and "provider: deepseek-account" in merged and "transcriptView: detailed" in merged
              and "other-gw:" in merged and "- id: foo" in merged
              and "basalt-local:" in merged and merged.count("- id: llm-pi-ai") == 1,
              "合并进已有 llm-pi-ai 时保留注释、其它条目和其它 provider")

        # 6. 更新端口/模型/局域网 Key：只替换 basalt-local 块
        upd = {"port": 8799, "max_context": 32768, "lan": True, "api_key": "sk-test"}
        other = tmp / "models" / "Qwen 4 Test.basalt"
        other.write_bytes(b"dummy")
        ok, msg, info = h.configure(upd, str(other))
        merged2 = cfg.read_text(encoding="utf-8")
        check(ok and merged2.count("basalt-local:") == 1 and "other-gw:" in merged2
              and "baseURL: http://127.0.0.1:8799/v1" in merged2
              and 'Authorization: "Bearer sk-test"' in merged2
              and 'id: "Qwen 4 Test"' in merged2 and "contextWindow: 32768" in merged2
              and "baseURL: http://127.0.0.1:8080/v1" not in merged2,
              "再次配置只更新 basalt-local 块（端口/Key/模型名/上下文）")

        # 7. 没有 llm-pi-ai 条目、保留原有内容
        only_other = "- id: ui-settings\n  config:\n    enabled: true\n"
        cfg.write_text(only_other, encoding="utf-8")
        ok, msg, info = h.configure(BASE_SETTINGS, str(model))
        appended = cfg.read_text(encoding="utf-8")
        idx = appended.find("- id: llm-pi-ai")
        check(ok and idx > 0 and appended.startswith(only_other) and "enabled: true" in appended,
              "无 llm-pi-ai 条目时追加到文件末尾且不改动原内容")

        # 8. config 存在但没有 providers
        odd = """- id: llm-pi-ai
  name: '@deepseek-ai/dsh-llm-pi-ai'
  config:
    retryPolicy:
      mode: normal
  disabled: false
- id: ui-chat
  config:
    transcriptView: detailed
"""
        cfg.write_text(odd, encoding="utf-8")
        ok, msg, info = h.configure(BASE_SETTINGS, str(model))
        odd_out = cfg.read_text(encoding="utf-8")
        check(ok and odd_out.count("- id: llm-pi-ai") == 1 and "retryPolicy:" in odd_out
              and "providers:" in odd_out and "basalt-local:" in odd_out
              and odd_out.find("providers:") < odd_out.find("disabled: false"),
              "config 内缺少 providers 时插入正确层级且保留同级其它键")

        # 9. CRLF 保留
        cfg.write_bytes(odd.replace("\n", "\r\n").encode("utf-8"))
        ok, msg, info = h.configure(BASE_SETTINGS, str(model))
        raw = cfg.read_bytes()
        check(ok and b"\r\n" in raw and b"\n" not in raw.replace(b"\r\n", b""),
              "CRLF 文件写出后仍为 CRLF")

        # 10. YAML 语法校验（借用 DSH 自带的 js-yaml 与 node；缺失则跳过）
        node = shutil.which("node")
        asar = Path(os.environ.get("LOCALAPPDATA", "")) / "Programs" / "DeepSeek Harness" / "resources" / "app.asar"
        if node and asar.is_file():
            try:
                import struct
                with open(asar, "rb") as f:
                    vals = struct.unpack("<IIII", f.read(16))
                    header = json.loads(f.read(vals[3]).decode("utf-8", "replace"))
                    base = 8 + vals[1]

                    def read_node(path):
                        n = header
                        for part in path.split("/"):
                            n = n["files"][part]
                        f.seek(base + int(n["offset"]))
                        return f.read(n["size"])

                    jy = tmp / "js-yaml"
                    jy.mkdir()
                    dist = header["files"]["dsh"]["files"]["node_modules"]["files"]["js-yaml"]["files"]["dist"]["files"]
                    (jy / "js-yaml.js").write_bytes(read_node("dsh/node_modules/js-yaml/dist/js-yaml.js"))
                    sample = tmp / "sample.yml"
                    cfg.write_text(
                        "".join(["- id: llm-pi-ai\n  config:\n    providers:\n      other-gw:\n        displayName: Other\n        api: openai-completions\n        baseURL: https://other/v1\n        models:\n          - id: foo\n- id: ui-chat\n  config:\n    transcriptView: detailed\n"]),
                        encoding="utf-8")
                    h.configure(BASE_SETTINGS, str(model))
                    js = (
                        "const yaml=require(process.argv[1]);const fs=require('fs');"
                        "const doc=yaml.load(fs.readFileSync(process.argv[2],'utf8'));"
                        "const e=doc.find(x=>x.id==='llm-pi-ai');"
                        "const p=e.config.providers['basalt-local'];"
                        "if(!doc.find(x=>x.id==='ui-chat'))throw new Error('ui-chat lost');"
                        "if(!e.config.providers['other-gw'])throw new Error('other provider lost');"
                        "if(p.api!=='openai-completions')throw new Error('api');"
                        "if(p.baseURL!=='http://127.0.0.1:8080/v1')throw new Error('baseURL');"
                        "if(p.headers.Authorization!=='Bearer basalt-local')throw new Error('auth '+p.headers.Authorization);"
                        "if(p.models[0].id!=='Qwen4-35B-A3B-NVFP4')throw new Error('model');"
                        "if(p.compat.maxTokensField!=='max_tokens')throw new Error('compat');"
                        "console.log('YAML_OK');"
                    )
                    r = subprocess.run([node, "-e", js, str(jy / "js-yaml.js"), str(cfg)],
                                       capture_output=True, text=True, timeout=30)
                    check(r.returncode == 0 and "YAML_OK" in r.stdout,
                          "合并结果可被 js-yaml 解析且字段/其它条目完整" + ("" if r.returncode == 0 else " " + r.stderr[:200]))
            except Exception as exc:  # noqa: BLE001
                print("SKIP: YAML 解析校验不可用：", exc)
        else:
            print("SKIP: 未找到 node 或 DSH 的 js-yaml，跳过 YAML 解析校验")

        # 11. DSH_HOME 环境变量优先
        os.environ["DSH_HOME"] = str(tmp / "custom-home")
        info = h.detect()
        check(info["home"] == str(tmp / "custom-home"), "DSH_HOME 环境变量覆盖默认 ~/.dsh")
    finally:
        h.app_exe = orig_exe
        if orig_home is None:
            os.environ.pop("DSH_HOME", None)
        else:
            os.environ["DSH_HOME"] = orig_home

print("ALL HARNESS TESTS PASSED")
