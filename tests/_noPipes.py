# -*- coding: utf-8 -*-
"""在**受限沙箱**下也能拿到外部命令输出的办法（第 12 批之后新加的坑）。

⚠ 坑是什么：
    2026-09-29 用户以管理员身份重启 DSH 之后，Windows 的 workspace-write 沙箱
    **真的生效了**（以前它起不来，所以每条命令都要人批一次）。代价是：

    **受限的子进程建不了匿名管道** —— 于是
    `subprocess.run(..., capture_output=True)` 直接炸：

        PermissionError: [WinError 5] 拒绝访问。
          ... _winapi.CreatePipe(None, 0)

    同样，PowerShell 里把一个**外部程序**的输出接进 `| Select-String` 也会报
    「Program 'xxx.exe' failed to run: Access is denied」。

✅ 两个可行写法：
    ① 外部程序**直接跑、不接管道**，让输出自己打出来（harness 能收到）；
    ② 程序内部的输出捕获改成**写临时文件再读**（本模块干的事）。

用法：
    from _noPipes import run_text
    out = run_text(["git", "show", "HEAD:detector.py"])
"""
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))


def run_text(argv, cwd=None, timeout=None, check=False, env=None):
    """跑一个外部命令，返回它的 stdout 文字（用临时文件，不建管道）。

    出错时返回空串（跟"命令失败"一个待遇），需要严格判断就传 check=True。
    """
    with tempfile.TemporaryFile() as f:
        try:
            r = subprocess.run(list(argv), cwd=cwd, stdout=f, env=env,
                               stderr=subprocess.DEVNULL, timeout=timeout)
        except Exception:
            return ""
        if check and r.returncode != 0:
            return ""
        f.seek(0)
        return f.read().decode("utf-8", "replace")


def run_text_rc(argv, cwd=None, timeout=None, env=None):
    """同上，但连退出码一起返回 `(code, text)`。"""
    with tempfile.TemporaryFile() as f:
        try:
            r = subprocess.run(list(argv), cwd=cwd, stdout=f, env=env,
                               stderr=subprocess.DEVNULL, timeout=timeout)
        except Exception:
            return -1, ""
        f.seek(0)
        return r.returncode, f.read().decode("utf-8", "replace")


if __name__ == "__main__":
    code, out = run_text_rc(["git", "rev-parse", "--short", "HEAD"])
    print(f"自检：git rev-parse 退出码={code} 输出={out.strip()!r}")
    print("[ok] 临时文件那种写法在受限沙箱下能用" if out.strip()
          else "[!!] 没拿到输出")
