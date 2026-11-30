# -*- coding: utf-8 -*-
"""喜马拉雅 x2m/x3m 与咪咕 mg3d 解密.

算法与常量来自 unlock-music（DMCA 下架前的 MIT 许可版本），经
libparakeet（MIT, Jixun Wu）的 C++ 实现交叉验证；全部为纯标准库实现。

x2m/x3m: 前 1024 字节按固定乱序表重排后异或固定密钥，其余透明拷贝。
mg3d   : 每 32 字节为一个密钥周期，对每个字节减去密钥的对应字节；
         密钥从文件头后面一段全大写 HEX 文本块中枚举恢复（keyless）。
"""
from __future__ import annotations

from . import DecodeResult, DecryptError

def _keys_from_env():
    """可选：从环境变量读取 x2m/x3m 的密钥（hex）。

    新版喜马拉雅的乱序表与内容密钥不是文件内嵌的固定常量，需要外部提供：
      X2M_KEY / X3M_KEY          内容密钥（hex）
      X2M_SCRAMBLE / X3M_SCRAMBLE  乱序表（1024 个十进制数，逗号分隔）
    不提供时回退到旧版本使用的固定常量。
    """
    import os
    out = {}
    for name, kind in (("X2M_KEY", "x2m"), ("X3M_KEY", "x3m")):
        v = os.environ.get(name)
        if v:
            try:
                out[kind] = bytes.fromhex(v)
            except ValueError:
                pass
    return out


def _scramble_from_env():
    import os
    out = {}
    for name, kind in (("X2M_SCRAMBLE", "x2m"), ("X3M_SCRAMBLE", "x3m")):
        v = os.environ.get(name)
        if not v:
            continue
        try:
            table = [int(x) for x in v.split(",")]
        except ValueError:
            continue
        if len(table) == 1024:
            out[kind] = table
    return out


_OVERRIDE = _keys_from_env()
_SCRAMBLE_OVERRIDE = _scramble_from_env()


def reload_overrides():
    """Re-read the environment (used by the test suite and after a config change)."""
    global _OVERRIDE, _SCRAMBLE_OVERRIDE
    _OVERRIDE = _keys_from_env()
    _SCRAMBLE_OVERRIDE = _scramble_from_env()

_SCRAMBLE = (
    681, 683, 340, 682, 680, 684, 339, 679, 685, 338, 678, 1023, 0, 341, 686, 337,
    677, 1022, 1, 342, 687, 336, 676, 1021, 2, 343, 688, 335, 675, 1020, 3, 344,
    689, 334, 674, 1019, 4, 345, 690, 333, 673, 1018, 5, 346, 691, 332, 672, 1017,
    6, 347, 692, 331, 671, 1016, 7, 348, 693, 330, 670, 1015, 8, 349, 694, 329,
    669, 1014, 9, 350, 695, 328, 668, 1013, 10, 351, 696, 327, 667, 1012, 11, 352,
    697, 326, 666, 1011, 12, 353, 698, 325, 665, 1010, 13, 354, 699, 324, 664, 1009,
    14, 355, 700, 323, 663, 1008, 15, 356, 701, 322, 662, 1007, 16, 357, 702, 321,
    661, 1006, 17, 358, 703, 320, 660, 1005, 18, 359, 704, 319, 659, 1004, 19, 360,
    705, 318, 658, 1003, 20, 361, 706, 317, 657, 1002, 21, 362, 707, 316, 656, 1001,
    22, 363, 708, 315, 655, 1000, 23, 364, 709, 314, 654, 999, 24, 365, 710, 313,
    653, 998, 25, 366, 711, 312, 652, 997, 26, 367, 712, 311, 651, 996, 27, 368,
    713, 310, 650, 995, 28, 369, 714, 309, 649, 994, 29, 370, 715, 308, 648, 993,
    30, 371, 716, 307, 647, 992, 31, 372, 717, 169, 510, 855, 32, 373, 718, 170,
    511, 856, 33, 374, 719, 171, 512, 857, 34, 375, 720, 172, 513, 858, 35, 376,
    721, 173, 514, 859, 36, 377, 722, 174, 515, 860, 37, 378, 723, 175, 516, 861,
    38, 379, 724, 176, 517, 862, 39, 380, 725, 177, 518, 863, 40, 381, 726, 178,
    519, 864, 41, 382, 727, 179, 520, 865, 42, 383, 728, 180, 521, 866, 43, 384,
    729, 181, 522, 867, 44, 385, 730, 182, 523, 868, 45, 386, 731, 183, 524, 869,
    46, 387, 732, 184, 525, 870, 47, 388, 733, 185, 526, 871, 48, 389, 734, 186,
    527, 872, 49, 390, 735, 187, 528, 873, 50, 391, 736, 188, 529, 874, 51, 392,
    737, 189, 530, 875, 52, 393, 738, 190, 531, 876, 53, 394, 739, 191, 532, 877,
    54, 395, 740, 192, 533, 878, 55, 396, 741, 193, 534, 879, 56, 397, 742, 194,
    535, 880, 57, 398, 743, 195, 536, 881, 58, 399, 744, 196, 537, 882, 59, 400,
    745, 197, 538, 883, 60, 401, 746, 198, 539, 884, 61, 402, 747, 199, 540, 885,
    62, 403, 748, 200, 541, 886, 63, 404, 749, 201, 542, 887, 64, 405, 750, 202,
    543, 888, 65, 406, 751, 203, 544, 889, 66, 407, 752, 204, 545, 890, 67, 408,
    753, 205, 546, 891, 68, 409, 754, 206, 547, 892, 69, 410, 755, 207, 548, 893,
    70, 411, 756, 208, 549, 894, 71, 412, 757, 209, 550, 895, 72, 413, 758, 210,
    551, 896, 73, 414, 759, 211, 552, 897, 74, 415, 760, 212, 553, 898, 75, 416,
    761, 213, 554, 899, 76, 417, 762, 214, 555, 900, 77, 418, 763, 215, 556, 901,
    78, 419, 764, 216, 557, 902, 79, 420, 765, 217, 558, 903, 80, 421, 766, 218,
    559, 904, 81, 422, 767, 219, 560, 905, 82, 423, 768, 220, 561, 906, 83, 424,
    769, 221, 562, 907, 84, 425, 770, 222, 563, 908, 85, 426, 771, 223, 564, 909,
    86, 427, 772, 224, 565, 910, 87, 428, 773, 225, 566, 911, 88, 429, 774, 226,
    567, 912, 89, 430, 775, 227, 568, 913, 90, 431, 776, 228, 569, 914, 91, 432,
    777, 229, 570, 915, 92, 433, 778, 230, 571, 916, 93, 434, 779, 231, 572, 917,
    94, 435, 780, 232, 573, 918, 95, 436, 781, 233, 574, 919, 96, 437, 782, 234,
    575, 920, 97, 438, 783, 235, 576, 921, 98, 439, 784, 236, 577, 922, 99, 440,
    785, 237, 578, 923, 100, 441, 786, 238, 579, 924, 101, 442, 787, 239, 580, 925,
    102, 443, 788, 240, 581, 926, 103, 444, 789, 241, 582, 927, 104, 445, 790, 242,
    583, 928, 105, 446, 791, 243, 584, 929, 106, 447, 792, 244, 585, 930, 107, 448,
    793, 245, 586, 931, 108, 449, 794, 246, 587, 932, 109, 450, 795, 247, 588, 933,
    110, 451, 796, 248, 589, 934, 111, 452, 797, 249, 590, 935, 112, 453, 798, 250,
    591, 936, 113, 454, 799, 251, 592, 937, 114, 455, 800, 252, 593, 938, 115, 456,
    801, 253, 594, 939, 116, 457, 802, 254, 595, 940, 117, 458, 803, 255, 596, 941,
    118, 459, 804, 256, 597, 942, 119, 460, 805, 257, 598, 943, 120, 461, 806, 258,
    599, 944, 121, 462, 807, 259, 600, 945, 122, 463, 808, 260, 601, 946, 123, 464,
    809, 261, 602, 947, 124, 465, 810, 262, 603, 948, 125, 466, 811, 263, 604, 949,
    126, 467, 812, 264, 605, 950, 127, 468, 813, 265, 606, 951, 128, 469, 814, 266,
    607, 952, 129, 470, 815, 267, 608, 953, 130, 471, 816, 268, 609, 954, 131, 472,
    817, 269, 610, 955, 132, 473, 818, 270, 611, 956, 133, 474, 819, 271, 612, 957,
    134, 475, 820, 272, 613, 958, 135, 476, 821, 273, 614, 959, 136, 477, 822, 274,
    615, 960, 137, 478, 823, 275, 616, 961, 138, 479, 824, 276, 617, 962, 139, 480,
    825, 277, 618, 963, 140, 481, 826, 278, 619, 964, 141, 482, 827, 279, 620, 965,
    142, 483, 828, 280, 621, 966, 143, 484, 829, 281, 622, 967, 144, 485, 830, 282,
    623, 968, 145, 486, 831, 283, 624, 969, 146, 487, 832, 284, 625, 970, 147, 488,
    833, 285, 626, 971, 148, 489, 834, 286, 627, 972, 149, 490, 835, 287, 628, 973,
    150, 491, 836, 288, 629, 974, 151, 492, 837, 289, 630, 975, 152, 493, 838, 290,
    631, 976, 153, 494, 839, 291, 632, 977, 154, 495, 840, 292, 633, 978, 155, 496,
    841, 293, 634, 979, 156, 497, 842, 294, 635, 980, 157, 498, 843, 295, 636, 981,
    158, 499, 844, 296, 637, 982, 159, 500, 845, 297, 638, 983, 160, 501, 846, 298,
    639, 984, 161, 502, 847, 299, 640, 985, 162, 503, 848, 300, 641, 986, 163, 504,
    849, 301, 642, 987, 164, 505, 850, 302, 643, 988, 165, 506, 851, 303, 644, 989,
    166, 507, 852, 304, 645, 990, 167, 508, 853, 305, 646, 991, 168, 509, 854, 306,
)

_X2M_KEY = b"xml"
_X3M_KEY = bytes.fromhex("3339383964313131616164353631333934306634666334346236333962323932")
_SEG = 32


def decrypt_ximalaya(data: bytes, x3: bool = False,
                     scramble=None, content_key=None) -> DecodeResult:
    """x2m/x3m: reorder the first 1024 bytes and XOR with a content key.

    Old ximalaya files use fixed tables/keys (the constants in this module).
    Newer files need per-song parameters supplied by the caller.
    """
    if len(data) < 1024:
        raise DecryptError("x2m/x3m 文件过短")
    kind = "x3m" if x3 else "x2m"
    if scramble is not None:
        table = scramble
    elif kind in _SCRAMBLE_OVERRIDE:
        table = _SCRAMBLE_OVERRIDE[kind]
    else:
        table = _SCRAMBLE
    if content_key is not None:
        key = content_key
    elif kind in _OVERRIDE:
        key = _OVERRIDE[kind]
    else:
        key = _X3M_KEY if x3 else _X2M_KEY
    out = bytearray(data)
    src = bytes(data[:1024])
    for i in range(1024):
        out[i] = src[table[i]] ^ key[i % len(key)]
    return DecodeResult(data=bytes(out))


def _is_upper_hex(b: bytes) -> bool:
    return all(0x30 <= c <= 0x39 or 0x41 <= c <= 0x46 for c in b)


def _try_key(data: bytes, key: bytes) -> bool:
    """Verify a candidate key by decrypting the RIFF/WAVE header."""
    h = bytearray(data[:256])
    for i in range(len(h)):
        h[i] = (h[i] - key[i % _SEG]) & 0xFF
    if bytes(h[:4]) != b"RIFF" or bytes(h[8:16]) != b"WAVEfmt ":
        return False
    fmt = int.from_bytes(bytes(h[16:20]), "little")
    if fmt not in (16, 18, 40):
        return False
    pos = 20 + fmt
    if pos + 8 > len(h):
        return False
    if not all(0x20 <= c <= 0x7E for c in h[pos:pos + 4]):
        return False
    nxt = pos + 8 + int.from_bytes(bytes(h[pos + 4:pos + 8]), "little")
    if nxt + 4 <= len(h) and not all(0x20 <= c <= 0x7E for c in h[nxt:nxt + 4]):
        return False
    return True


def _freq_key(data: bytes) -> bytes | None:
    """Recover the 32-byte key by frequency analysis of the first 4 KiB.

    Encrypted mg3d files contain ASCII-HEX filler bytes; at each position
    modulo 32 the most frequent HEX character is the corresponding key byte.
    """
    seg = data[:0x1000]
    if len(seg) < 0x1000:
        return None
    freq = [dict() for _ in range(32)]
    for i, c in enumerate(seg):
        if 0x30 <= c <= 0x39 or 0x41 <= c <= 0x46:
            freq[i % 32][c] = freq[i % 32].get(c, 0) + 1
    if any(not f for f in freq):
        return None
    return bytes(max(f, key=f.get) for f in freq)


def decrypt_mg3d(data: bytes) -> DecodeResult:
    """Keyless mg3d: recover the key from an embedded HEX block or by frequency."""
    key = None
    for off in range(_SEG, min(_SEG * 40, len(data) - _SEG), _SEG):
        cand = data[off:off + _SEG]
        if not _is_upper_hex(cand):
            continue
        if _try_key(data, cand):
            key = cand
            break
    if key is None:
        key = _freq_key(data)
    if key is None:
        raise DecryptError("mg3d 未找到可用的密钥块")
    out = bytearray(data)
    for i in range(len(out)):
        out[i] = (out[i] - key[i % _SEG]) & 0xFF
    return DecodeResult(data=bytes(out))
