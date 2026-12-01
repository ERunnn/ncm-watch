# 更新记录

格式参照 [Keep a Changelog](https://keepachangelog.com/zh-CN/1.1.0/)，版本号遵循语义化版本。

## [Unreleased]

## [1.6.0] — 2026-12-01

### 适配

- **咪咕音乐**：`.mg3d`。**keyless 解密**——密钥从文件内的 HEX 文本块或前 4 KiB 频率分析自动恢复，无需任何外部参数；算法移植自 [libparakeet](https://github.com/suisei/libparakeet)（MIT），已用官方向量验证。
  - 设置窗新增「咪咕音乐」标签页，自动识别 `Music/MiguMusic` 与咪咕客户端数据目录。

至此六个平台全部适配完成：网易云音乐、QQ 音乐、酷狗音乐、酷我音乐、喜马拉雅、咪咕音乐，共 29 种加密后缀。


## [1.5.0] — 2026-12-01

### 适配

- **喜马拉雅**：`.x2m` / `.x3m`（头部 1024 字节按乱序表重排后异或内容密钥）。算法移植自 [libparakeet](https://github.com/suisei/libparakeet)（MIT），已用官方向量验证。
  - 旧版文件用内置固定表即可解密。
  - 新版文件的乱序表与内容密钥不内嵌在文件里，需通过 `X2M_SCRAMBLE` / `X2M_KEY` / `X3M_SCRAMBLE` / `X3M_KEY` 提供。
  - 设置窗新增「喜马拉雅」标签页，自动识别 `Music/Ximalaya` 与喜马拉雅客户端数据目录。


## [1.4.0] — 2026-12-01

### 适配

- **酷我音乐**：`.kwm`（32 字节掩码异或）。设置窗新增「酷我音乐」标签页，自动识别 `Music/Kuwo` 与酷我客户端数据目录。
- 新增 KWM 测试向量：用真实转码出的 MP3 按 KWM 掩码规则加密生成，验证解密后字节与原音频一致。


## [1.3.0] — 2026-12-01

### 适配

- **酷狗音乐**：`.kgm` / `.kgma` / `.vpr` / `.kgg` / `.vgm`。
  - v2 / v3 由 music-unlock 解密（LZMA 压缩大表密钥 + V2 掩码异或），已用官方样本验证。
  - **v4**（新版）另需客户端 `KGMusicV3.db` 里的两张密钥表与 slot key：可用 `KGM_V4_SLOT_TABLE` / `KGM_V4_FILE_TABLE` / `KGM_V4_SLOT_KEYS` 指定；缺密钥时会明确报错而不是静默失败。
  - 设置窗新增「酷狗音乐」标签页，自动识别 `Music/KuGou`、酷狗客户端数据目录等常见位置。


## [1.2.0] — 2026-12-01

### 适配

- **QQ 音乐**：19 种加密格式 —— `.qmc0/.qmc2/.qmc3/.qmc6/.qmc8/.qmcflac/.qmcflac1/.qmcogg/.qmcogg1/.tkm/.mflac/.mflac0/.mflac1/.mgg/.mgg0/.mgg1/.mgg2/.mgg3/.mma3`。
  - 解密后端 [music-unlock](https://github.com/zqy857/music-unlock)（MIT，纯标准库），覆盖 Map / 静态表 / RC4 三种子算法与 TEA 密钥解密。
  - 设置窗新增「QQ 音乐」标签页，自动识别 `Music/QQMusic`、`Documents/QQMusic`、腾讯客户端目录等常见位置。

### 新增

- **格式兜底**：解密后的字节无法嗅探时，按后缀推断音频格式（`.mflac`→FLAC、`.mgg`→Ogg、`.mg3d`→WAV 等），避免误判为未知格式。


## [1.1.0] — 2026-12-01

首个多平台版本：设置窗按平台分区，每个平台可以单独设置下载目录。

### 新增

- **多平台配置骨架**：配置文件新增 `platforms` 字段，每个平台独立记录下载目录与启用状态；旧的单一 `watch_dir` 配置会自动迁移，不影响升级。
- **按平台监控**：每个平台只扫描自己的目录、只认自己的加密后缀，互不干扰。
- **设置窗分区**：标签页按平台划分，每个标签页有下载目录输入框、浏览按钮、自动识别按钮和启用开关；输出格式等全局项收进「通用设置」标签页。
- **目录自动识别**：按平台探测常见安装/下载目录（网易云、QQ 音乐、酷狗、酷我、喜马拉雅、咪咕），识别结果直接填入对应标签页。
- **目录状态提示**：输入目录后即时提示「目录不存在 / 目录存在（N 个条目）」。

### 适配

- **网易云音乐**：`.ncm`（AES-128-ECB 密钥段 + RC4 音频流，含封面补抓）。

## [1.0.0] — 2026-11-30

首个可用版本。

### 新增

- **后台监控**：轮询网易云下载目录，`size + mtime` 连续两次一致才转换，避免读到半成品；支持子目录与 `--once` 单次扫描。
- **解密**：基于 `ncmdump-py` 1.1.6 解 `.ncm`（AES-128-ECB 密钥段 + RC4 音频流），还原音频与元数据。
- **真转码**：新增 `transcode.py`——`libsndfile` 1.2.2（ctypes 直调 dll）+ `lameenc` 1.9 编码 320 kbps MP3；FLAC / WAV / OGG 由 libsndfile 直接写出。不依赖 ffmpeg，exe 仅增约 1 MB。
- **格式选项**：默认格式（原样）/ 统一转成 MP3 / FLAC / WAV / OGG。
- **标签与封面搬运**：mutagen 在 FLAC Picture 与 ID3 APIC 之间互转，保留 title / artist / album / date / genre / tracknumber。
- **歌词跟随**：输出目录和源目录不同时，同名 `.lrc` 自动复制到输出目录。
- **守护**：守护进程 + 工作进程（5 秒内自动重启）、Windows 互斥锁（禁止双开）、连续 30 次快速退避到 10 分钟。
- **开机自启**：写入 HKCU Run，带 `--autostart-launch` 标志静默启动。
- **配置热重载**：设置窗保存后后台几秒内换配置，无需重启。
- **设置窗**：tkinter 单页；自动探测网易云下载路径；白标题栏（DWM 强制）、窗口与弹窗按外框精确居中；投喂入口（微信/支付宝收款码）。
- **安全兜底**：删除 `.ncm` 前确认弹窗；转码失败保留原格式；写入前校验输出非空。
- **日志**：`ncm-watch.log` 记录每首歌的成功 / 跳过 / 失败原因。

### 修复

- 歌名含 `feat.` / `vol.` / `pt.` 等带点片段时，默认格式输出的文件名会被截断：`Artist - Song (feat. Someone).flac` 变成 `Artist - Song (feat.flac`。根因是 `ncmdump` 的 `dump_music()` 内部调用 `Path.with_suffix()`，把名字里最后一个点当成了扩展名。现在改为先解密到无点的临时名（`_ncmwatch_staging`）再重命名到目标文件。
- 转码路径同样改为无点临时名，避免中途产生畸形文件名。

### 已知限制

- 仅 Windows；`lameenc` 为 cp312 扩展，3.13 可解密但不能转码。
- m4a / aac 源无法解码，按原格式输出。
- 无损转 MP3 是不可逆降质。
