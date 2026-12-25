"""共享路径解析：测试/验证脚本放在工作区 build/ 或交接包解压目录根下都能直接运行。

布局约定：
    <root>/basalt-launcher/            源码树（app.py、launcher/、web/、dist/…）
    <root>/_paths.py  test_*.py  verify_*.py
工作区里 <root> 就是 build/；交接包解压后 <root> 是解压出来的目录。
打包产物目录可用环境变量 BASALT_OUT_DIR 覆盖，否则工作区自动用 output/<id>/stage3，
其他机器回退到 <root>/release（verify_exe.py 会自动创建）。
"""
import os
from pathlib import Path

HERE = Path(__file__).resolve().parent
if (HERE / "launcher").is_dir():
    SRC = HERE
elif (HERE / "basalt-launcher").is_dir():
    SRC = HERE / "basalt-launcher"
elif (HERE.parent / "basalt-launcher").is_dir():
    SRC = HERE.parent / "basalt-launcher"


def out_dir():
    env = os.environ.get("BASALT_OUT_DIR")
    if env:
        return Path(env)
    ws = HERE.parent / "output" / "f9af678c-b7cc-482b-bc73-ce1cf39c9b07" / "stage3"
    if ws.is_dir():
        return ws
    return HERE / "release"


OUT_DIR = out_dir()
