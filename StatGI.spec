# -*- mode: python ; coding: utf-8 -*-
# StatGI 1.0.0 打包配置 —— 文件夹版（onedir）
# 新版骨架：core/ services/ ui/ updater/ module_files/ 都在项目根下
from PyInstaller.utils.hooks import collect_all
from PyInstaller.building.datastruct import TOC

datas = [
    ('icons', 'icons'),
    ('models', 'models'),
    ('app_icon.ico', '.'),
    # 内置公告：远程都拉不到时兜底（打包后落 _internal\notice.json）
    ('发布版/公告/notice.json', '.'),
    # 内置模块兜底（bgi）
    ('module_files', 'module_files'),
]
binaries = []
hiddenimports = [
    'qt_module_repo', 'qt_sticky', 'qt_checklist',
    'win32api', 'win32gui', 'win32con',
    'PySide6.QtWebEngineWidgets', 'PySide6.QtWebEngineCore', 'PySide6.QtWebChannel',
]

# RapidOCR 自带模型和 onnxruntime 的 dll，必须整包收
tmp_ret = collect_all('rapidocr_onnxruntime')
datas += tmp_ret[0]
binaries += tmp_ret[1]
hiddenimports += tmp_ret[2]

# 用不到的 Qt 模块排掉（⚠ 不能排 WebEngine/WebChannel/Svg/OpenGL/Network）
excludes = [
    'tkinter', '_tkinter', 'customtkinter', 'pystray',
    'torch', 'torchvision', 'functorch', 'torchgen', 'triton',
    'PySide6.QtQml', 'PySide6.QtQuick', 'PySide6.QtQuick3D',
    'PySide6.QtQuickWidgets',
    'PySide6.Qt3DCore', 'PySide6.Qt3DRender', 'PySide6.Qt3DInput',
    'PySide6.Qt3DLogic', 'PySide6.Qt3DAnimation', 'PySide6.Qt3DExtras',
    'PySide6.QtMultimedia', 'PySide6.QtMultimediaWidgets',
    'PySide6.QtSpatialAudio',
    'PySide6.QtCharts', 'PySide6.QtDataVisualization', 'PySide6.QtGraphs',
    'PySide6.QtGraphsWidgets',
    'PySide6.QtBluetooth', 'PySide6.QtNfc', 'PySide6.QtPositioning',
    'PySide6.QtLocation', 'PySide6.QtSerialPort', 'PySide6.QtSensors',
    'PySide6.QtDesigner', 'PySide6.QtUiTools', 'PySide6.QtHelp',
    'PySide6.QtTest', 'PySide6.QtSql', 'PySide6.QtPdf',
    'PySide6.QtPdfWidgets',
    'PySide6.QtRemoteObjects', 'PySide6.QtScxml', 'PySide6.QtStateMachine',
    'PySide6.QtTextToSpeech', 'PySide6.QtNetworkAuth',
    'PySide6.QtHttpServer', 'PySide6.QtWebSockets',
    'matplotlib', 'scipy', 'pandas', 'sklearn', 'skimage',
    'IPython', 'jupyter', 'notebook', 'pytest',
]

a = Analysis(
    ['ui/main.py'],
    pathex=['.', 'core', 'services', 'ui', 'updater'],
    binaries=binaries,
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=excludes,
    noarchive=False,
    optimize=0,
)

# 瘦身：剔掉确认用不到的大文件
_DROP_KEYWORDS = (
    'opencv_videoio_ffmpeg',
    'qt6quick', 'qt6qml',
    '_avif',
    'qt6pdf',
)
_DROP_IMAGE_PLUGINS = ('qtiff', 'qicns', 'qgif', 'qpdf')


_LOCALE_KEEP = ('zh-cn.pak', 'zh-tw.pak', 'en-us.pak', 'en-gb.pak')


def _drop(name):
    low = str(name).lower().replace('\\', '/')
    if any(k in low for k in _DROP_KEYWORDS):
        return True
    # Chromium 调试资源 / 开发者工具资源：正式用户用不到（省 ~88MB）
    if '.debug.' in low or 'qtwebengine_devtools_resources' in low:
        return True
    # WebEngine 语言包只留中文/英文（省 ~40MB）
    if 'qtwebengine_locales/' in low:
        base0 = low.rsplit('/', 1)[-1]
        if base0 not in _LOCALE_KEEP:
            return True
    # PySide6 自带翻译只留中文/英文（省 ~5MB）
    if '/translations/' in low and low.endswith('.qm'):
        base0 = low.rsplit('/', 1)[-1]
        if 'zh_cn' not in base0 and 'zh_tw' not in base0 and '_en' not in base0:
            return True
    base = low.rsplit('/', 1)[-1]
    if 'imageformats' in low and any(base.startswith(p) for p in _DROP_IMAGE_PLUGINS):
        return True
    return False


_before = sum(1 for _ in a.binaries) + sum(1 for _ in a.datas)
a.binaries = TOC([x for x in a.binaries if not _drop(x[0])])
a.datas = TOC([x for x in a.datas if not _drop(x[0])])
_after = len(a.binaries) + len(a.datas)
print(f'[瘦身] 过滤掉 {_before - _after} 个用不到的文件')

pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name='StatGI',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    upx_exclude=[],
    runtime_tmpdir=None,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon=['app_icon.ico'],
)

coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=True,
    upx_exclude=[],
    name='StatGI',
)
