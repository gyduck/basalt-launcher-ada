# -*- coding: utf-8 -*-
"""launcher.log 轮转与 excepthook 的单测(P2 回归)。"""
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from launcher import main as m

def test_rotation():
    with tempfile.TemporaryDirectory() as td:
        p = Path(td) / "launcher.log"
        p.write_bytes(b"x" * (m.LOG_MAX_BYTES + 10))
        m.rotate_launcher_log(p)
        assert not p.exists(), "主日志应已轮转走"
        assert (Path(td) / "launcher.log.1").exists(), ".1 应存在"
        for i in range(2, m.LOG_KEEP + 1):
            assert not (Path(td) / ("launcher.log.%d" % i)).exists(), "超出的旧份应丢弃"
        # 未满阈值不轮转
        p.write_bytes(b"y" * 10)
        m.rotate_launcher_log(p)
        assert p.exists() and (Path(td) / "launcher.log.1").exists()
    print("PASS: launcher.log 轮转(阈值/顺移/丢弃/未满不动)")

def test_hooks_installed():
    import threading
    m.install_exception_hooks()
    assert sys.excepthook is not sys.__excepthook__, "主线程 excepthook 应被接管"
    assert threading.excepthook is not None, "线程 excepthook 应被接管"
    print("PASS: excepthook 已接管(主线程+线程)")

if __name__ == "__main__":
    test_rotation()
    test_hooks_installed()
    print("ALL PASS")
