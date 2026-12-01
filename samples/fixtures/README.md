# 测试样本（真实加密文件）

这些不是我们自己造的文件，而是 **libparakeet** 项目 fixture 目录里的**真实加密样本**，
用来验证解密器在音乐平台实际下发的文件上确实能工作。

## 来源与许可

- 上游项目：[GorhamChan/libparakeet](https://github.com/GorhamChan/libparakeet)
  （[suisei/libparakeet](https://github.com/suisei/libparakeet) 的 fork，上游已删除）
- 项目许可：MIT
- 里面的音频由上游作者用 ffmpeg `-c:a libvorbis -ab 32k -ac 1` 编码，
  素材是 [Pixabay](https://pixabay.com/users/royalty_free_music-30304778/) 的
  免版税音效，因此这些文件可以自由分发。

> 注意：这些样本的**明文都是同一段 35KB 的 Ogg**，所以解出来的音频都一样。
> 它们的价值在于**加密容器结构**，不在于音频内容本身。

## 文件清单

| 文件 | 平台 | 说明 |
| --- | --- | --- |
| `test.ncm` | 网易云音乐 | 与 ncmdump 的密钥派生不同的一支变体 |
| `test_qmc1.qmcogg` | QQ 音乐 | qmc1（ogg 容器） |
| `test_qmc2_map.mgg` | QQ 音乐 | qmc2 + map 变换 |
| `test_qmc2_rc4.mgg` | QQ 音乐 | qmc2 + rc4 变换 |
| `test_qmc2_rc4_EncV2.mgg` | QQ 音乐 | qmc2 + rc4 + 二代密钥封装 |
| `test_kgm_v2.kgm` | 酷狗音乐 | v2 |
| `test_kgm_v3.kgm` | 酷狗音乐 | v3 |
| `test_kgm_v4.kgm` | 酷狗音乐 | v4（需要下面两张密钥表） |
| `test_kgm_v4_slotkey_table.bin` | 酷狗音乐 | v4 slot 密钥表（内容是占位文本） |
| `test_kgm_v4_filekey_table.bin` | 酷狗音乐 | v4 file 密钥表（内容是占位文本） |
| `test_kuwo.kwm` | 酷我音乐 | 容器结构与 music-unlock 的实现不同 |
| `test_xmly.x2m` | 喜马拉雅 | v2 |
| `test_xmly.x3m` | 喜马拉雅 | v3 |
| `test.mg3d` | 咪咕音乐 | keyless |

## 跑测试

```bat
python tests\test_fixtures.py
```

酷狗 v4 需要指到密钥表，上游测试用的 slot 1 密钥是 `09AZ`：

```bat
set KGM_V4_SLOT_TABLE=samples\fixtures\test_kgm_v4_slotkey_table.bin
set KGM_V4_FILE_TABLE=samples\fixtures\test_kgm_v4_filekey_table.bin
set KGM_V4_SLOT_KEYS=1:3039415A
```

（测试文件里已经自己设好了这三个变量。）

## 当前状态

能解出真音频：**咪咕**（mg3d）、**酷狗**（v2 / v3 / v4）。

还没通的写在 `tests/test_fixtures.py` 里，分两类：

- `KNOWN_FAILURES` —— 直接报错（ncm 变体、kwm 变体、qmc2 map / rc4）
- `SILENT_FAILURES` —— **能跑通但解出来是乱码**（QQ 音乐 qmc1 / qmc2、喜马拉雅 x2m / x3m）

第二类更危险：工具会报告成功，用户拿到的却是垃圾音频。修好之后要把条目挪进
`SUPPORTED`，测试会主动提醒。
