# ncm-watch

<img src="assets/logo.png" width="96" alt="ncm-watch logo" />

[![Release](https://img.shields.io/github/v/release/ERunnn/ncm-watch?style=flat-square)](https://github.com/ERunnn/ncm-watch/releases/latest)
[![License](https://img.shields.io/github/license/ERunnn/ncm-watch?style=flat-square)](https://github.com/ERunnn/ncm-watch/blob/main/LICENSE)
[![Platform](https://img.shields.io/badge/platform-Windows%2010%2F11-blue?style=flat-square)](https://github.com/ERunnn/ncm-watch#项目简介)
[![Python](https://img.shields.io/badge/python-3.12-3776AB?style=flat-square)](https://github.com/ERunnn/ncm-watch#获取与运行)
[![Downloads](https://img.shields.io/github/downloads/ERunnn/ncm-watch/total?style=flat-square&color=orange)](https://github.com/ERunnn/ncm-watch/releases)
[![Last commit](https://img.shields.io/github/last-commit/ERunnn/ncm-watch?style=flat-square)](https://github.com/ERunnn/ncm-watch/commits/main)
[![Size](https://img.shields.io/github/repo-size/ERunnn/ncm-watch?style=flat-square&color=green)](https://github.com/ERunnn/ncm-watch)

> **音乐自动转换工具** —— 下载完的歌，交给它自己变成能播的。六个平台，29 种加密格式。

音乐自动转换工具：盯着音乐平台的下载目录（每个平台可单独设置，也可一键自动识别），一旦发现新增的加密音频文件（`.ncm` / `.qmc` / `.kgm` / `.kwm` / `.x2m` / `.mg3d` 等 29 种），就自动解密成能播放的音频，并按你指定的格式转码（默认原样输出，也可统一转成 MP3 / FLAC / WAV / OGG），标签、封面、专辑信息原样保留。Windows 后台常驻——无窗口、无托盘图标、崩溃自重启、开机自启。

**下载一首歌，几秒后同目录里出现能拖进任何播放器的 mp3 / flac。**

**① 在网易云里点下载**

![source](docs/demo-source.png)

**② 几秒后，同一个文件夹里出现转好的音频** —— 标签、封面、专辑信息原样搬过来

![result](docs/demo-after-mp3.png)

**③ 完整流程录屏**（网易云点下载 → 后台自动转换 → 音频出现）

<video src="docs/demo-flow.mp4" poster="docs/demo-flow-poster.jpg" controls width="640"></video>

[![录屏演示：网易云点下载 → 后台自动转换 → 音频出现](docs/demo-flow-poster.jpg)](docs/demo-flow.mp4)

[▶ 在新标签页打开录屏 / 下载（48 秒 · 1.9 MB）](docs/demo-flow.mp4)

**English** — *ncm-watch* is a Windows tray-less background watcher for Netease Cloud Music downloads: it detects new `.ncm` files, decrypts them, optionally re-encodes to mp3 / flac / wav / ogg, and moves tags + cover art over. Python + tkinter, no ffmpeg. **你可能在找**：ncm 转 mp3 · ncm 转 flac · 网易云下载自动转换 · ncm 解密工具 · 后台监控下载目录

## 目录

- [项目简介](#项目简介)
- [功能介绍](#功能介绍)
- [获取与运行](#获取与运行)
- [常见问题](#常见问题)
- [贡献与致谢](#贡献与致谢)
- [附录](#附录)

* * *

## 项目简介

| | |
| --- | --- |
| **做什么** | 监控下载目录 → 发现新加密音频 → 解密 → 按需转码 → 搬运标签封面 → 输出到指定目录 |
| **平台** | Windows 10/11 桌面程序，单文件 exe（约 14 MB）或 Python 源码 |
| **不做什么** | 不下载音乐、不联网、不上传文件、不做「无损升频」这类假提升、不跨平台 |

> **先弄清一件事**：`.ncm` 是加密壳，不是音频编码格式。解出来的就是网易云原本的音频——下载时选 mp3 就得到 mp3，选无损就得到 flac。这一步零重编码、零损失；只有你主动选「统一转成 MP3」时才会真的重编码。

## 功能介绍

**监控** 轮询目录（默认 2 秒）· 文件大小 + mtime 连续两次一致才动手 · 子目录可选 · 单次扫描模式 `--once` · **按平台分区**：每个平台只扫自己的目录、只认自己的格式

**解密** `.ncm` 走 `ncmdump-py`（AES 密钥段 + RC4，含封面补抓）；QQ 音乐 19 种 `.qmc` / `.mflac` / `.mgg`、酷狗 `.kgm` / `.vpr`、酷我 `.kwm` 走 `music-unlock`（MIT，纯标准库，已用官方向量验证）；喜马拉雅 `.x2m` / `.x3m`、咪咕 `.mg3d`、酷狗 `.kgm` v4 走 `libparakeet` 算法的纯 Python 移植（MIT，已用官方向量验证）

**转码** 「默认格式」原样输出；或统一转成 **MP3**（lameenc，320 kbps）/ **FLAC** / **WAV** / **OGG**（libsndfile 直写）。不需要 ffmpeg

**标签** mutagen 搬运 title / artist / album / date / genre / tracknumber 与封面（FLAC Picture ↔ ID3 APIC 互转）

**歌词** 输出目录与源目录不同时，同名 `.lrc` 自动复制过去

**保活** 守护进程 + 工作进程（挂了 5 秒内拉起）· Windows 互斥锁（禁止双开）· 配置热重载 · 开机自启（HKCU Run，带静默标志）

**设置** tkinter 窗口左侧选平台、右侧改这一个平台：下载目录、输出目录、启用开关，目录都可一键自动识别 + 浏览；「通用设置」里放输出格式与后台行为

**输出位置** 每个平台各有一个输出目录，留空就输出到该平台的监控目录（和源文件放一起）；指定别的目录时同名 `.lrc` 会自动复制过去

### 效果

用三首真实下载的无损歌做演示，同一批 `.ncm`（19.0 / 16.8 / 28.2 MB），跑两种输出模式。

**输入** —— 网易云下载目录里的 `.ncm`：

![before](docs/demo-before.png)

**输出 A · 默认格式** —— 原样解出，零重编码、零损失；无损歌得到 FLAC（码率 1000 kbps 以上）：

![default](docs/demo-after-default.png)

**输出 B · 统一转成 MP3** —— 真重编码 320 kbps，标签、封面、专辑信息原样保留，体积约为四分之一：

![mp3](docs/demo-after-mp3.png)

两种模式可以分别指定输出目录；上表是同一批歌在同一目录下的对照。

### 三个容易忽略的细节

- **稳定判定**：`.ncm` 落盘是渐进的，只看「文件存在」会读到半成品。程序要求 `size + mtime` 连续两次轮询不变才开始解密。
- **转码兜底**：m4a / aac 源 libsndfile 解不了码，会按原格式输出并记日志；转码中途失败也会保留原格式文件，**不丢歌**。
- **热重载**：改完设置点保存，后台几秒内自动换配置，不用停服务、不用重打包。

### 界面

左边是平台列表（每个平台后面直接显示「已配置 / 未设置 / 已停用」），右边是这个平台的下载目录、输出目录和启用开关；输出格式和后台行为在左下角「通用设置」里：

![settings](docs/ui-settings.png)

![general settings](docs/ui-general.png)

![output format menu](docs/ui-format-menu.png)

后台日志（每首都有记录，跳过/失败原因也写在这里）：

![log](docs/demo-log.png)

## 获取与运行

**直接用**：双击 `dist\ncm-watch.exe` → 设置窗 → 点「保存并启动」。之后它就是后台进程，双击同一个 exe 才会再弹设置窗。

**从源码**：

```bash
python ncm_watch.py --foreground   # 前台单进程，能看到日志
python ncm_watch.py                 # 弹设置窗 → 保存后进守护（和 exe 默认行为一致）
python ncm_watch.py --once          # 只补扫一遍存量文件（不弹窗）
python ncm_watch.py --once --watch-dir D:\xxx --output-dir D:\yyy   # 命令行覆盖
python settings_gui.py config.json  # 单独打开设置窗做测试
```

依赖已在 `vendor/` 内（ncmdump / music-unlock / mutagen / pycryptodome / lameenc），`lib/libsndfile_x64.dll` 是转码内核，**都不需要另装**。

**环境**：Windows 10/11；打包与转码需要 Python 3.12（`lameenc` 是 cp312 扩展；3.13 可跑解密但不能转码）。

**打包成单文件 exe**：

```bash
py -3.12 -m PyInstaller --onefile --noconsole --name ncm-watch ^
  --icon "assets/ncm-watch.ico" --paths vendor ^
  --add-data "compat;compat" --add-data "assets/icon32.b64;assets" ^
  --add-data "assets/qr_wechat.png;assets" --add-data "assets/qr_alipay.png;assets" ^
  --add-data "vendor/music_unlock/assets;music_unlock/assets" ^
  --add-binary "lib/libsndfile_x64.dll;lib" ^
  --exclude-module rich --exclude-module markdown_it --exclude-module mdurl ^
  --exclude-module pygments --exclude-module PIL ncm_watch.py
```

产物 `dist\ncm-watch.exe`（约 14 MB），配置与日志都写在 exe 旁边。`build.bat` 封装了同一条命令。

### 使用流程

```
① 双击 exe → ② 确认目录与格式 → ③ 点「保存并启动」→ ④ 去音乐平台下载 → ⑤ 几秒后音频出现
```

想改设置：**再双击同一个 exe** 即可，后台会自动换配置。

## 常见问题

**下载了歌但没反应？**
先看同目录的 `ncm-watch.log`。最常见的原因：选了「统一转成 MP3」而这首本来是无损 flac——现在会转码，日志会写「已转成 mp3」；如果日志写「无法转成」，说明源是 m4a/aac。其次是文件还在下载中（稳定判定要求连续两次不变）。

**选了「统一转成 MP3」，为什么输出目录里还是 flac？**
说明转码失败并兜底保留了原格式，日志会写 `转码失败 ... 已保留原格式 flac`。

**标签 / 封面丢了？**
本工具用 mutagen 搬运，正常情况完整保留。极老版本的 `.ncm` 可能不带封面图，程序会尝试按元数据 URL 补抓（离线时等 `net_timeout` 秒后继续，不影响音频）。

**勾了「转换成功后删除 .ncm」，网易云里歌没了？**
会弹确认框说明后果。删除后网易云「下载管理 → 已下载」里这首单曲将无法识别、不能播放，只保留转出来的音频。默认关闭。

**怎么确认它在后台跑？怎么停？**
任务管理器里会看到 `ncm-watch.exe`。停止：`stop.bat`；取消开机自启：`uninstall-autostart.bat` 或在设置窗取消勾选。

## 贡献与致谢

**反馈与贡献**

- 问题请到 [Issues](https://github.com/ERunnn/ncm-watch/issues)，附上 `ncm-watch.log` 相关片段、Windows 版本、`.ncm` 来源（别附音乐文件本身）。
- 欢迎 PR；提交前请跑 `python selftest.py` 并说明改动影响的行为。

**致谢**

- 解密内核 [ncmdump-py](https://github.com/ww-rm/ncmdump-py)（MIT），本地做了两处精简补丁（去 rich、PIL 可选）。
- 转码内核 [libsndfile](https://libsndfile.github.io/libsndfile/)（LGPL-2.1）与 [lameenc](https://github.com/chrisstaite/lameenc)（LGPL-3.0），以动态库/扩展形式分发。
- 标签处理 [mutagen](https://github.com/quodlibet/mutagen)；AES 实现 [pycryptodome](https://github.com/Legrandin/pycryptodome)。
- 完整版权与许可声明见 [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md)。
- 本项目代码采用 [MIT License](LICENSE)。

## 附录

- **自检**：`python selftest.py`（16 项，含真实音频转码、标签封面搬运、带点歌名文件名、m4a 兜底、配置热重载）
- **目录**：`ncm_watch.py`（监控与守护）、`transcode.py`（libsndfile + lameenc 转码与标签搬运）、`settings_gui.py`（设置窗与弹窗）、`compat/`（Python 3.13 的 `imghdr` 兼容层）、`vendor/`（依赖）、`lib/`（libsndfile dll）、`tests/`、`docs/`（截图）、`tools/`
- **配置字段**：见下表
- **给 AI 的说明**：[llms.txt](llms.txt)
- **已知限制**：仅 Windows；m4a/aac 无法解码；无损转 MP3 不可逆；新版网易云下载的 `.ncm` 可能不含封面
- **更新记录**：[CHANGELOG.md](CHANGELOG.md)
- **许可**：代码 [MIT](LICENSE)；第三方归属见 [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md)

| 字段 | 默认值 | 含义 |
| --- | --- | --- |
| `platforms` | `{}` | 每个平台一份配置，键为 `netease` / `qq` / `kugou` / `kuwo` / `ximalaya` / `migu` |
| `platforms.*.watch_dir` | `""` | 该平台的下载目录；留空则该平台不监控 |
| `platforms.*.output_dir` | `""` | 该平台的输出目录；留空输出到该平台的监控目录。设成其他目录时同名 `.lrc` 会一起复制 |
| `platforms.*.enabled` | `true` | 该平台是否启用 |
| `output_format` | `"all"` | `all` 保留原格式；`mp3` / `flac` / `wav` / `ogg` 统一转码（真重编码，带标签封面） |
| `delete_source` | `false` | 转换成功后删除 `.ncm`（确认输出非空才删；设置窗开启时会弹确认） |
| `recursive` | `true` | 是否监控子文件夹 |
| `poll_interval` | `2.0` | 扫描间隔（秒） |
| `stable_checks` | `2` | 大小与 mtime 连续 N 次不变才转换 |
| `net_timeout` | `5` | 内网无封面时联网补抓的超时（秒） |
| `autostart` | `true` | 打包版守护启动时自动注册/刷新登录自启 |

> 旧版配置里的全局 `watch_dir` / `output_dir` 会自动迁移到所有平台，不用手动改。
