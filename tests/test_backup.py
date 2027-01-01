# -*- coding: utf-8 -*-
"""检查「一键备份 / 恢复」：备份 → 改数据 → 恢复 → 数据回来了吗。

用独立临时目录跑，绝不动你真实的数据。
"""
import json
import shutil
import sys
from pathlib import Path as _P
_ROOT = _P(__file__).resolve().parent.parent
for _d in ("core", "services", "ui", "tests"):
    _p = str(_ROOT / _d)
    if _p not in sys.path:
        sys.path.insert(0, _p)

import tempfile
import zipfile
from pathlib import Path

sys.stdout.reconfigure(encoding='utf-8', errors='replace')

FAILED = []


def check(name, got, want):
    ok = got == want
    print(('  ✓ ' if ok else '  ✗ ') + name + ('' if ok else f'\n      实际 {got!r}\n      期望 {want!r}'))
    if not ok:
        FAILED.append(name)
    return ok


tmp = Path(tempfile.mkdtemp(prefix='statgi_backup_'))
(tmp / 'config').mkdir()
(tmp / 'data').mkdir()

# 造点假数据
(tmp / 'config' / 'settings.json').write_text(
    json.dumps({"enabled": True, "time": "03:58", "groups": ["开门"]},
               ensure_ascii=False), encoding='utf-8')
(tmp / 'data' / 'history.json').write_text(
    json.dumps({"2026-10-14": {"mora": 123456}}, ensure_ascii=False), encoding='utf-8')
(tmp / 'data' / 'names.json').write_text(
    json.dumps(["摩拉", "狗粮"], ensure_ascii=False), encoding='utf-8')
(tmp / 'data' / 'notice_cache.json').write_text('{"x":1}', encoding='utf-8')   # 不该进备份

sys.path.insert(0, r'E:\收益识别')
sys.path.insert(0, r'E:\收益识别\ui')
import paths
paths.app_dir = lambda: tmp          # 把"程序目录"指到临时目录
import backup as B

print('=== ① 备份 ===')
zip_path = tmp / 'my_backup.zip'
ok, msg = B.make(zip_path, version='0.9.7-test')
print('  ' + msg.replace('\n', '\n  '))
check('备份成功', ok, True)
check('备份文件存在', zip_path.is_file(), True)

with zipfile.ZipFile(zip_path) as z:
    names = set(z.namelist())
check('备份里有设置', 'config/settings.json' in names, True)
check('备份里有收益记录', 'data/history.json' in names, True)
check('备份里有名单', 'data/names.json' in names, True)
check('备份里没有缓存（notice_cache）', 'data/notice_cache.json' in names, False)
check('备份里有说明文件', B.MANIFEST in names, True)

print()
print('=== ② 看一眼预览（给界面用的）===')
pv = B.preview(zip_path)
print(f"  来源={pv['source']}  时间={pv['time']}  版本={pv['version']}")
print(f"  文件 {len(pv['files'])} 个: " + ', '.join(n for n, _ in pv['files']))
check('预览列出的文件数', len(pv['files']), 3)
pv2 = B.preview()
print(f"  本机现在的可备份文件 {len(pv2['files'])} 个")

print()
print('=== ③ 把数据改坏（模拟"重装/乱改"）===')
(tmp / 'config' / 'settings.json').write_text('{"enabled": false}', encoding='utf-8')
(tmp / 'data' / 'history.json').write_text('{}', encoding='utf-8')
(tmp / 'data' / 'names.json').unlink()
check('名单文件已删掉', (tmp / 'data' / 'names.json').exists(), False)

print()
print('=== ④ 恢复 ===')
ok, msg = B.restore(zip_path)
print('  ' + msg.replace('\n', '\n  '))
check('恢复成功', ok, True)
check('设置回来了',
      json.loads((tmp / 'config' / 'settings.json').read_text(encoding='utf-8'))['time'],
      '03:58')
check('收益记录回来了',
      json.loads((tmp / 'data' / 'history.json').read_text(encoding='utf-8'))['2026-10-14']['mora'],
      123456)
check('被删的名单文件也回来了', (tmp / 'data' / 'names.json').is_file(), True)
safety = list((tmp / '备份').glob('恢复前_*'))
check('恢复前的旧数据被另存了', len(safety), 1)
if safety:
    old = json.loads((safety[0] / 'config' / 'settings.json').read_text(encoding='utf-8'))
    check('另存的那份是"改坏后"的旧数据', old.get('enabled'), False)

print()
print('=== ⑤ 拿个不是备份的文件试试（不能瞎恢复）===')
bad = tmp / 'not_a_backup.zip'
with zipfile.ZipFile(bad, 'w') as z:
    z.writestr('随便.txt', 'hello')
ok2, why = B.check(bad)
check('识别出这不是备份', ok2, False)
print('  ' + why)
ok3, why3 = B.restore(bad)
check('拒绝恢复不明文件', ok3, False)

print()
if FAILED:
    print(f'[FAIL] {len(FAILED)} 条没过: ' + ', '.join(FAILED))
else:
    print('[PASS] 备份/恢复 全部通过 ✓')
shutil.rmtree(tmp, ignore_errors=True)
sys.exit(1 if FAILED else 0)
