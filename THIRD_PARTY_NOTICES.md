# 第三方代码归属声明

本项目自身代码为独立实现，通过依赖库完成解密与转码。以下组件随 exe 一起分发，按各自许可要求保留归属声明。

---

## ncmdump-py — 解密内核

- 来源：https://github.com/ww-rm/ncmdump-py
- 版本：1.1.6
- 使用位置：`vendor/ncmdump/`
- 许可：MIT
- 用途：解析 `.ncm` 容器（AES-128-ECB 密钥段、RC4 音频流、元数据段），输出原始音频与标签
- 本地改动（见 README「已知边界」）：`logger.py` 移除 `rich` 依赖；`core.py` 将 Pillow 改为可选（无 Pillow 时 FLAC 封面宽度/高度字段记 0，音频与封面照常写入）

```
MIT License

Copyright (c) ncmdump-py contributors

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

---

## libsndfile — 解码/编码（FLAC / WAV / OGG、MP3 解码）

- 来源：https://libsndfile.github.io/libsndfile/
- 版本：1.2.2（`lib/libsndfile_x64.dll`，取自 python-soundfile 0.14.0 官方 Windows wheel 的 `_soundfile_data`）
- 使用位置：`transcode.py`（ctypes 直接调用 `sf_open` / `sf_readf_short` / `sf_writef_short` / `sf_close`）
- 许可：LGPL-2.1
- 说明：本程序以**动态链接**方式调用该 DLL，DLL 文件独立存在（`lib/libsndfile_x64.dll`），用户可自行替换为兼容版本；未修改其源码。
  LGPL 完整文本见 https://www.gnu.org/licenses/old-licenses/lgpl-2.1.html

---

## lameenc — MP3 编码

- 来源：https://github.com/chrisstaite/lameenc
- 版本：1.9.0（`vendor/lameenc.cp312-win_amd64.pyd`，PyPI 官方 Windows wheel）
- 使用位置：`transcode.py`（`lameenc.Encoder`，320 kbps / quality 2）
- 许可：LGPL-3.0
- 说明：以 Python 扩展形式动态加载，未修改其源码。LGPL-3.0 完整文本见 https://www.gnu.org/licenses/lgpl-3.0.html

---

## mutagen — 音频标签读写

- 来源：https://github.com/quodlibet/mutagen
- 版本：1.48.1
- 使用位置：`transcode.py::copy_metadata`（读取/写入 ID3、Vorbis comment、FLAC Picture）
- 许可：GPL-2.0-or-later
- 说明：以 Python 库形式被导入使用，未修改其源码。

---

## pycryptodome — AES 实现

- 来源：https://github.com/Legrandin/pycryptodome
- 版本：3.x（`vendor/Crypto/`）
- 使用位置：`vendor/ncmdump/`（AES-128-ECB 解密密钥段）
- 许可：BSD-2-Clause / Public Domain

---

## music-unlock — QQ 音乐 / 酷狗 / 酷我 解密内核

- 来源：https://github.com/zqy857/music-unlock
- 版本：0.2.0
- 使用位置：`vendor/music_unlock/`（含 `assets/kugou_key.xz`）
- 许可：MIT（全文见 `THIRD_PARTY_music-unlock.txt`）
- 用途：解密 QQ 音乐 QMC 系列（map / 静态表 / RC4）、酷狗 KGM/KGMA/VPR、酷我 KWM 等加密音频，输出原始流
- 本地改动：无（原样 vendor）

```
MIT License

Copyright (c) 2026 zqy857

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

---

## libparakeet — 喜马拉雅 / 咪咕 / 酷狗 v4 算法来源

- 来源：https://github.com/suisei/libparakeet
- 使用位置：`vendor/music_unlock/formats/extra.py`（喜马拉雅 x2m/x3m、咪咕 mg3d）、`vendor/music_unlock/formats/kgm_v4.py`（酷狗 KGM v4）
- 许可：MIT（Copyright (c) 2022 Jixun Wu）
- 用途：算法移植为本项目的纯 Python 实现（C++ → Python），测试向量沿用其 fixture
- 本地改动：全部改写为 Python 标准库实现（无 C++ 依赖、无第三方运行时）；`vendor/music_unlock/assets/kgm_v4_*.bin` 为其 MIT 测试用密钥表

```
MIT License

Copyright (c) 2022 Jixun Wu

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

---

## Pillow — 仅供源码模式读取封面尺寸

- 来源：https://python-pillow.org/
- 使用位置：`vendor/ncmdump/core.py`（可选依赖）；**打包时已 `--exclude-module PIL` 排除**
- 许可：MIT-CMU (HPND)

---

## 免责声明

本项目不提供、不下载、不分发任何音乐内容，仅对用户本机已存在的 `.ncm` 文件做格式转换。
`.ncm` 及其加密方式的实现归属网易云音乐；使用者应确保自己对相关音频拥有合法使用权。
