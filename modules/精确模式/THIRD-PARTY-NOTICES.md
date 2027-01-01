# 第三方组件与许可说明 / Third-Party Notices

本仓库整体以 **AGPL-3.0** 发布（完整文本见根目录 `LICENSE`）。以下为随附 / 引用的第三方组件、来源与许可。
所有上游源码与许可文本也随发布包提供（见 `third_party/`）。

## 1. 插件与注入模块（AGPL-3.0）

| 项目 | 说明 |
|---|---|
| 名称 | FufuLauncher.UnlockerIsland（Haku-taku 构建配方打包） |
| 上游源码 | <https://github.com/FufuLauncher/FufuLauncher.UnlockerIsland>（提交 `4955579d4a9e5211b694966e69f0dfd9bba8ed0c`，AGPL-3.0） |
| 构建包装 | <https://github.com/Haku-taku/FufuLauncher.UnlockerIsland.Build>（tag `upstream-4955579d4a9e-49996608106.1`） |
| 配置来源 | <https://github.com/CodeCubist/FufuLauncher--Plugins>（`config.ini` 默认项参考其设置，发布包中已调整默认值） |
| 本仓库随附文件 | `Plugins/FuFuPlugin/FufuLauncher.UnlockerIsland.dll`、`Launcher.dll`、`third_party/FuFuPlugin-source.tar.gz` |
| 改动说明 | 未修改插件逻辑。`Launcher.dll` 仅对上游 `source/Launcher/Launcher.cpp` 做了两处 MinGW 兼容改动（`ofstream/ifstream` 的 `std::wstring` → `.c_str()`），补丁见 `third_party/launcher-build/Launcher-mingw.patch`；用 w64devkit g++ 重新编译。 |

- 插件 DLL SHA-256：`3013d4333a9c85d4aedd365ca95332016e9dc94e61575301fac2b6e2b0ab32bb`（与上游 `SHA256SUMS` 一致，原样转发）。
- 上游源码完整快照（含 `LICENSE`、`README.md`、`SOURCE-README.txt`、`build-info.json` 与 vendored MinHook）见 `third_party/FuFuPlugin-source.tar.gz`。
- 插件用于游戏 **7.3**；其他游戏版本需要上游发布新版本。

## 2. FufuLauncher（MIT）

FPS 悬浮窗的早期实现与思路参考 FufuLauncher（`Services/App/FpsOverlayService.cs`，ETW DXGI Present 计数 + 系统 CPU / GPU 占用统计）。
本仓库将其数据采集逻辑移植到 `FpsOverlayService.cs`，界面重写为 WPF 圆角卡片 `FpsOverlayWindow.cs`（并加入拖动/缩放/位置记忆）。
MIT 许可与版权声明（© 2025 Dev. CodeCubist）见 `third_party/FufuLauncher-LICENSE-MIT.txt`：

```
MIT License

Copyright (c) 2025 Dev. CodeCubist

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.
```

## 3. Microsoft.Diagnostics.Tracing.TraceEvent（MIT）

- 用于读取 ETW（DXGI Present 事件）计算帧率；通过 NuGet `Microsoft.Diagnostics.Tracing.TraceEvent` 3.2.4 引用。
- 版权：© Microsoft Corporation；许可：MIT。
- 项目：<https://github.com/microsoft/perfview>（TraceEvent 库）。

```
MIT License

Copyright (c) Microsoft Corporation

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.
```

## 4. MinHook（MIT）

随上游插件源码 vendored（`third_party/FuFuPlugin-source.tar.gz` 内 `source/vendor/minhook/`），版权 © 2009-2017 Tsuda Kageyu；
完整许可见压缩包内 `source/vendor/minhook/LICENSE.txt`。

```
MinHook - The Minimalistic API Hooking Library for x64/x86
Copyright (C) 2009-2017 Tsuda Kageyu.
All rights reserved.

Redistribution and use in source and binary forms, with or without
modification, are permitted provided that the following conditions
are met:
 1. Redistributions of source code must retain the above copyright
    notice, this list of conditions and the following disclaimer.
 2. Redistributions in binary form must reproduce the above copyright
    notice, this list of conditions and the following disclaimer in the
    documentation and/or other materials provided with the distribution.

THIS SOFTWARE IS PROVIDED BY THE COPYRIGHT HOLDERS AND CONTRIBUTORS
"AS IS" AND ANY EXPRESS OR IMPLIED WARRANTIES, INCLUDING, BUT NOT
LIMITED TO, THE IMPLIED WARRANTIES OF MERCHANTABILITY AND FITNESS FOR
A PARTICULAR PURPOSE ARE DISCLAIMED. IN NO EVENT SHALL THE COPYRIGHT
HOLDER OR CONTRIBUTORS BE LIABLE FOR ANY DIRECT, INDIRECT, INCIDENTAL,
SPECIAL, EXEMPLARY, OR CONSEQUENTIAL DAMAGES (INCLUDING, BUT NOT LIMITED
TO, PROCUREMENT OF SUBSTITUTE GOODS OR SERVICES; LOSS OF USE, DATA, OR
PROFITS; OR BUSINESS INTERRUPTION) HOWEVER CAUSED AND ON ANY THEORY OF
LIABILITY, WHETHER IN CONTRACT, STRICT LIABILITY, OR TORT (INCLUDING
NEGLIGENCE OR OTHERWISE) ARISING IN ANY WAY OUT OF THE USE OF THIS
SOFTWARE, EVEN IF ADVISED OF THE POSSIBILITY OF SUCH DAMAGE.
```

## 5. 美术素材

- 贴纸图标、头像插画、应用图标与图标原图（`Assets/icons_sheet.png`、`Assets/icon_source.png`、`Assets/hero_512.png` 等）
  为项目作者提供并随本项目一并分享；如你希望保留全部权利或更换许可，请在发布前自行调整并在 README 中注明。
- 角色「莉奈娅」及《原神》相关名称、形象的版权归米哈游 / HoYoverse 所有；本项目为非官方同人/学习性质，不包含游戏本体资源，
  角色名与同人插画仅用于描述与装饰。若你计划公开传播，请自行评估同人素材与角色名的使用风险。

## 6. 游戏本体

本仓库**不包含**《原神》游戏本体、游戏资源、账号信息或登录凭据。插件仅在运行时注入到本机已安装的游戏进程中。
