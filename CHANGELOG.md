# 更新记录

格式参照 [Keep a Changelog](https://keepachangelog.com/zh-CN/1.1.0/)，版本号遵循语义化版本。

## [Unreleased]

### 新增

- **多平台支持**：除网易云 `.ncm` 外，新增 QQ 音乐 `.qmc0/.qmc2/.qmc3/.qmcflac/.qmcogg/.tkm/.mflac/.mgg`、酷狗 `.kgm/.kgma/.vpr/.kgg`、酷我 `.kwm` 等 25 种加密后缀；同一套后台监控、转码、标签封面搬运链路复用。
- 新格式解密后端为 [music-unlock](https://github.com/zqy857/music-unlock)（MIT，纯 Python 标准库），已 vendor 到 `vendor/music_unlock/`，无需额外安装。
- 测试新增 2 项：QMC0 / KGM 官方向量经完整 watcher 链路解密并输出；扫描器覆盖全部 26 种加密后缀。

- **喜马拉雅 `.x2m/.x3m`**：算法移植自 MIT 许可的 libparakeet（Python 重写，已用官方向量验证）。旧版文件用内置固定表可直接解；新版文件的乱序表与内容密钥不内嵌在文件里，需外部提供（`X2M_SCRAMBLE` / `X2M_KEY` / `X3M_SCRAMBLE` / `X3M_KEY` 环境变量）。
- **咪咕 `.mg3d`**：keyless 解密已实现——密钥从文件内的 HEX 文本块或前 4 KiB 频率分析自动恢复，无需外部参数，已用官方向量验证。
- **酷狗 `.kgm` v4**：算法移植自 libparakeet（已用官方向量验证）。需要酷狗客户端 `KGMusicV3.db` 里的两张密钥表与 slot key，vendor 内附带的是测试用表；真实使用需从本机酷狗导出后用 `KGM_V4_SLOT_TABLE` / `KGM_V4_FILE_TABLE` / `KGM_V4_SLOT_KEYS` 指定。v2/v3 免密钥，完整支持。

### 已知限制

- 上述三种格式的新版/新版本需要外部密钥参数，本工具不做密钥抓取（不读取酷狗客户端的 SQLCipher 数据库）。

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
