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

全部 12 个加密样本都能解出真 Ogg：**网易云**（ncm）、**QQ 音乐**（qmc1 /
qmc2 map / qmc2 rc4 / qmc2 rc4 EncV2）、**酷狗**（v2 / v3 / v4）、**酷我**（kwm）、
**喜马拉雅**（x2m / x3m）、**咪咕**（mg3d）。

原本失败的格式由 `vendor/music_unlock/formats/parakeet.py` 补齐，算法来自
libparakeet 的参考实现（MIT）；它只在主后端报错或解出非音频时兜底，不影响
已能正常解密的真实下载文件。

上游 fixture 用的是它自己的测试密钥，不内嵌在文件里。测试通过环境变量注入
（`QMC1_KEY` / `NCM_CORE_KEY` / `KWM_V1_KEY` / `X2M_KEY` / `X3M_KEY` /
`X2M_SCRAMBLE` / `X3M_SCRAMBLE`），`tests/test_fixtures.py` 已经自动设好。
QQ 音乐 qmc2 的 seed / EncV2 常量来自 libparakeet 的 CLI 默认值，已内置。

`tests/test_fixtures.py` 会检查目录里每个加密样本都有对应的 `SUPPORTED` 条目，
并验证解密结果是真的音频容器（不只是长度正确）——以后再出现「报成功但给乱码」
的情况会立刻失败。
