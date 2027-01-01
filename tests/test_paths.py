# -*- coding: utf-8 -*-
"""core/paths.py 全量测试：开发模式 + 冻结模式（模拟）+ 资源查找。"""
import shutil
import sys
import tempfile
from pathlib import Path

import _env
from _env import check, summary


def _make_fake_frozen(fake_root, with_icons_dir=False, with_file=None):
    """造一个假的"打包后可执行文件目录 + _MEIPASS"，并切换 sys 属性"""
    exe_dir = fake_root / "install"
    meipass = fake_root / "meipass"
    exe_dir.mkdir(parents=True)
    meipass.mkdir(parents=True)
    (exe_dir / "StatGI.exe").write_bytes(b"")
    if with_icons_dir:
        (exe_dir / "icons").mkdir()
    if with_file:
        (exe_dir / with_file).write_bytes(b"exe-side")
        (meipass / with_file).write_bytes(b"bundled")
    return exe_dir, meipass


def main():
    rs = []
    import paths

    # ---------- 开发模式 ----------
    check(rs, "开发模式 app_dir = 项目根", paths.app_dir(), _env.ROOT)
    check(rs, "resource_dir = app_dir", paths.resource_dir(), paths.app_dir())
    check(rs, "icons_dir = 项目根/icons", paths.icons_dir(), _env.ROOT / "icons")

    p = paths.resource_file("app.py")
    check(rs, "resource_file：项目根里的文件能找到",
          p.is_file() and p == _env.ROOT / "app.py", True)
    p2 = paths.resource_file("不存在的东西.xyz")
    check(rs, "resource_file：找不到就返回 app_dir/名字",
          p2, paths.app_dir() / "不存在的东西.xyz")

    # ---------- 冻结模式（模拟打包） ----------
    fake = Path(tempfile.mkdtemp(prefix="statgi_paths_"))
    try:
        exe_dir, meipass = _make_fake_frozen(fake)
        old_frozen = getattr(sys, "frozen", None)
        had_frozen = hasattr(sys, "frozen")
        old_exe = sys.executable
        old_mp = getattr(sys, "_MEIPASS", None)
        sys.frozen = True
        sys.executable = str(exe_dir / "StatGI.exe")
        sys._MEIPASS = str(meipass)

        check(rs, "冻结：app_dir = exe 所在文件夹", paths.app_dir(), exe_dir)
        check(rs, "冻结：resource_dir = app_dir", paths.resource_dir(), exe_dir)
        check(rs, "冻结：exe 旁没有 icons → 用 _MEIPASS/icons",
              paths.icons_dir(), meipass / "icons")

        (exe_dir / "icons").mkdir()
        check(rs, "冻结：exe 旁有 icons → 用 exe 旁 icons",
              paths.icons_dir(), exe_dir / "icons")

        (exe_dir / "app_icon.ico").write_bytes(b"ico")
        (meipass / "app_icon.ico").write_bytes(b"ico2")
        check(rs, "冻结：exe 旁优先于内置",
              paths.resource_file("app_icon.ico"), exe_dir / "app_icon.ico")
        check(rs, "冻结：exe 旁没有 → 用 _MEIPASS 里的",
              paths.resource_file("other.txt"), meipass / "other.txt")

        # 恢复
        if had_frozen:
            sys.frozen = old_frozen
        else:
            del sys.frozen
        sys.executable = old_exe
        if old_mp is None:
            try:
                del sys._MEIPASS
            except AttributeError:
                pass
        else:
            sys._MEIPASS = old_mp
    finally:
        shutil.rmtree(fake, ignore_errors=True)

    return summary("test_paths", rs)


if __name__ == "__main__":
    sys.exit(main())
