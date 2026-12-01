# coding: utf-8
"""按 libparakeet 的参考实现补齐的解密算法.

music-unlock 里已有的 QMC/NCM/KWM 实现对应早期格式; libparakeet 的
fixture 用的是另一套密钥派生与流变换。这里把那套算法完整移植过来，
作为格式检测失败或解出非音频时的候选后端。

算法与常量来自 MIT 许可的 GorhamChan/libparakeet 及其依赖 jixunmoe/libtc_tea。
密钥属于每个文件/每个客户端的参数，统一走环境变量提供，避免把测试密钥
硬编码进默认配置:

  QMC2_SEED / QMC2_ENCV2_KEY1 / QMC2_ENCV2_KEY2   QQ 音乐 qmc2
  QMC1_KEY                                        QQ 音乐 qmc1 静态密钥(128 字节 hex)
  NCM_CORE_KEY                                    网易云 AES core key(hex)
  KWM_V1_KEY                                      酷我 v1 基础密钥(32 字节 hex)
"""
from __future__ import annotations

import base64
import math
import os
import struct

from . import DecodeResult, DecryptError

_M32 = 0xFFFFFFFF
_DELTA = 0x9E3779B9

# libparakeet examples/qmc2 的默认值（真实 QQ 音乐客户端使用的常量）
_DEFAULT_QMC2_SEED = 123
_DEFAULT_QMC2_KEY1 = bytes([11, 12, 13, 14, 15, 16, 17, 18,
                            21, 22, 23, 24, 25, 26, 27, 28])
_DEFAULT_QMC2_KEY2 = bytes([31, 32, 33, 34, 35, 36, 37, 38,
                            41, 42, 43, 44, 45, 46, 47, 48])

_ENC_V2_PREFIX = b"QQMusic EncV2,Key:"


def _tea_decrypt_block(block: bytes, key: bytes) -> bytes:
    """libtc_tea 的 16 轮 TEA（区别于 music-unlock 的 32 轮实现）。"""
    y = int.from_bytes(block[:4], "big")
    z = int.from_bytes(block[4:8], "big")
    k = [int.from_bytes(key[i * 4:i * 4 + 4], "big") for i in range(4)]
    s = (16 * _DELTA) & _M32
    for _ in range(16):
        z = (z - ((((y << 4) + k[2]) & _M32) ^ ((y + s) & _M32) ^
                  (((y >> 5) + k[3]) & _M32))) & _M32
        y = (y - ((((z << 4) + k[0]) & _M32) ^ ((z + s) & _M32) ^
                  (((z >> 5) + k[1]) & _M32))) & _M32
        s = (s - _DELTA) & _M32
    return y.to_bytes(4, "big") + z.to_bytes(4, "big")


def tc_tea_cbc_decrypt(data: bytes, key: bytes) -> bytes:
    """tc_tea::CBC_Decrypt —— 带 salt/zero padding 的双 IV CBC 模式。"""
    if len(data) % 8 or len(data) < 16:
        raise DecryptError("TC TEA 密文长度非法")

    iv1 = 0
    iv2 = 0
    pos = 0

    def dec_round(out: bytearray, offset: int) -> None:
        nonlocal iv1, iv2, pos
        nxt1 = int.from_bytes(data[pos:pos + 8], "big")
        nxt2 = int.from_bytes(_tea_decrypt_block((nxt1 ^ iv2).to_bytes(8, "big"), key), "big")
        out[offset:offset + 8] = (nxt2 ^ iv1).to_bytes(8, "big")
        iv1, iv2 = nxt1, nxt2
        pos += 8

    header = bytearray(16)
    dec_round(header, 0)
    dec_round(header, 8)
    hdr_skip = 1 + (header[0] & 7) + 2
    real_len = len(data) - hdr_skip - 7
    if real_len < 0:
        raise DecryptError("TC TEA 填充长度非法")

    out = bytearray(real_len)
    copy_len = min(16 - hdr_skip, real_len)
    out[:copy_len] = header[hdr_skip:hdr_skip + copy_len]
    if real_len != copy_len:
        written = copy_len
        while written < real_len - 1:
            dec_round(out, written)
            written += 8
        # libtc_tea 复用 header[8:16] 存最后一个明文块，只取首字节;
        # header[9:16] 必须是 7 个零字节。
        dec_round(header, 8)
        out[written] = header[8]
    if any(header[9:16]):
        raise DecryptError("TC TEA zero padding 校验失败")
    return bytes(out)


def _simple_key(seed: int) -> bytes:
    """SimpleKeyGenerator: seed - 0.1, 每次 +0.1, |tan(x)|*100。"""
    value = float(seed) - 0.1
    out = bytearray()
    for _ in range(8):
        value += 0.1
        out.append(int(abs(math.tan(value)) * 100.0) & 0xFF)
    return bytes(out)


def _key_decrypt_v1(cipher: bytes, seed: int) -> bytes:
    if len(cipher) < 8:
        raise DecryptError("qmc2 密钥过短")
    simple = _simple_key(seed)
    tea_key = bytearray(16)
    for i in range(8):
        tea_key[i * 2] = simple[i]
        tea_key[i * 2 + 1] = cipher[i]
    return cipher[:8] + tc_tea_cbc_decrypt(cipher[8:], bytes(tea_key))


def _key_decrypt_v2(cipher: bytes, key1: bytes, key2: bytes) -> bytes:
    step = tc_tea_cbc_decrypt(cipher[len(_ENC_V2_PREFIX):], key1)
    step = tc_tea_cbc_decrypt(step, key2)
    return base64.b64decode(step)


def _qmc2_config():
    try:
        seed = int(os.environ.get("QMC2_SEED", str(_DEFAULT_QMC2_SEED)))
    except ValueError:
        seed = _DEFAULT_QMC2_SEED

    def key_env(name: str, default: bytes) -> bytes:
        raw = os.environ.get(name)
        if not raw:
            return default
        try:
            value = bytes.fromhex(raw)
        except ValueError:
            return default
        return value if len(value) == 16 else default

    return (seed,
            key_env("QMC2_ENCV2_KEY1", _DEFAULT_QMC2_KEY1),
            key_env("QMC2_ENCV2_KEY2", _DEFAULT_QMC2_KEY2))


def qmc2_key_decrypt(raw_b64: bytes) -> bytes:
    """把文件尾部的 base64 ekey 解成流密码密钥。"""
    key = base64.b64decode(raw_b64)
    seed, k1, k2 = _qmc2_config()
    if key.startswith(_ENC_V2_PREFIX):
        key = _key_decrypt_v2(key, k1, k2)
    return _key_decrypt_v1(key, seed)


def _qmc_footer(data: bytes) -> tuple[bytes, int]:
    """返回 (base64 ekey, 尾部长度)。"""
    if len(data) < 8:
        raise DecryptError("qmc 文件过短")
    if data[-4:] == b"QTag":
        meta_len = struct.unpack(">I", data[-8:-4])[0]
        if meta_len + 8 > len(data):
            raise DecryptError("qmc QTag 长度异常")
        meta = data[-8 - meta_len:-8]
        field = meta.split(b",")[0]
        return field, meta_len + 8
    size = struct.unpack("<I", data[-4:])[0]
    if 0 < size < 0x500:
        if size + 4 > len(data):
            raise DecryptError("qmc ekey 长度异常")
        return data[-4 - size:-4], size + 4
    raise DecryptError("未找到 qmc 文件尾密钥")


def qmc1_static_transform(data: bytes, key128: bytes) -> bytes:
    """QMC1 静态流: 128 字节循环异或，每 0x7fff 字节重置一次。"""
    out = bytearray(data)
    klen = len(key128)
    if not klen:
        raise DecryptError("QMC1 密钥为空")
    idx = 0
    page = 0
    for i in range(len(out)):
        out[i] ^= key128[idx]
        idx += 1
        if idx >= klen:
            idx = 0
        page += 1
        if page >= 0x7FFF:
            page = 0
            idx = 0
    if len(out) > 0x7FFF:
        b = 0x7FFF
        out[b] ^= key128[0x7FFF % klen] ^ key128[0]
    return bytes(out)


def qmc2_key_to_key128(key: bytes) -> bytes:
    """qmc2_map::to_key128 —— 逐字节循环移位后按 i^2 + 71214 重排。"""
    if not key:
        return bytes([0xCC]) * 128
    shift = 4
    long_key = bytearray()
    for b in key:
        long_key.append(((b << shift) | (b >> shift)) & 0xFF)
        shift = (shift + 1) & 7
    n = len(key)
    return bytes(long_key[(i * i + 71214) % n] for i in range(128))


class _Qmc2Rc4:
    def __init__(self, key: bytes, discard: int):
        n = len(key)
        self.s = [i & 0xFF for i in range(n)]
        j = 0
        for i in range(n):
            j = (j + self.s[i] + key[i % n]) % n
            self.s[i], self.s[j] = self.s[j], self.s[i]
        self.i = 0
        self.j = 0
        for _ in range(discard):
            self._forward()

    def _forward(self) -> None:
        n = len(self.s)
        self.i = (self.i + 1) % n
        self.j = (self.j + self.s[self.i]) % n
        self.s[self.i], self.s[self.j] = self.s[self.j], self.s[self.i]

    def next(self) -> int:
        self._forward()
        return self.s[(self.s[self.i] + self.s[self.j]) % len(self.s)]


def _segment_hash(key: bytes) -> float:
    h = 1
    for b in key:
        if b == 0:
            continue
        nxt = (h * b) & _M32
        if nxt == 0 or nxt < h:
            break
        h = nxt
    return float(h)


def qmc2_rc4_transform(data: bytes, key: bytes) -> bytes:
    """qmc2 RC4 流: 首 0x80 用分段异或，之后每 0x1400 一段重新初始化 RC4。"""
    n = len(key)
    if not n:
        raise DecryptError("qmc2 RC4 密钥为空")
    h = _segment_hash(key)
    mask = 0x1FF

    def seg_key(seg_id: int, seed: int) -> int:
        if seed == 0:
            return 0
        return int(h / float(seed * (seg_id + 1)) * 100.0)

    out = bytearray(data)
    for i in range(min(0x80, len(out))):
        seed = key[i % n]
        out[i] ^= key[seg_key(i, seed) % n]

    if len(out) <= 0x80:
        return bytes(out)

    end = min(0x1400, len(out))
    seed = key[0]
    rc4 = _Qmc2Rc4(key, 0x80 + (seg_key(0, seed) & mask))
    for i in range(0x80, end):
        out[i] ^= rc4.next()

    seg_id = 1
    pos = end
    while pos < len(out):
        seed = key[seg_id & mask]
        rc4 = _Qmc2Rc4(key, seg_key(seg_id, seed) & mask)
        end = min(pos + 0x1400, len(out))
        for i in range(pos, end):
            out[i] ^= rc4.next()
        pos = end
        seg_id += 1
    return bytes(out)


def decrypt_qmc(data: bytes) -> DecodeResult:
    """用 libparakeet 的 qmc1/qmc2 算法解密，失败时抛 DecryptError。"""
    ekey, footer_len = _qmc_footer(data)
    key = qmc2_key_decrypt(ekey)
    audio = data[:len(data) - footer_len]
    if len(key) >= 300:
        plain = qmc2_rc4_transform(audio, key)
    else:
        plain = qmc1_static_transform(audio, qmc2_key_to_key128(key))
    return DecodeResult(data=plain)


def decrypt_qmc1_static(data: bytes) -> DecodeResult:
    """qmc1 静态密钥路径：密钥由 QMC1_KEY 环境变量提供（hex）。"""
    raw = os.environ.get("QMC1_KEY", "")
    if not raw:
        raise DecryptError("未提供 QMC1_KEY")
    try:
        key = bytes.fromhex(raw)
    except ValueError:
        raise DecryptError("QMC1_KEY 不是合法 hex")
    if len(key) not in (58, 128, 256):
        raise DecryptError("QMC1_KEY 长度必须是 58/128/256 字节")
    if len(key) == 58:
        key = _qmc1_key58_to_128(key)
    elif len(key) == 256:
        key = bytes(key[(i * i + 83) % 256] for i in range(128))
    return DecodeResult(data=qmc1_static_transform(data, key))


def _qmc1_key58_to_128(key58: bytes) -> bytes:
    out = bytearray()
    p = 2

    def row(header: int, delta: int) -> None:
        nonlocal p
        out.append(header)
        for _ in range(7):
            out.append(key58[p])
            p += delta

    for _ in range(4):
        row(key58[0], 1)
        row(key58[1], 1)
    p -= 1
    for _ in range(4):
        row(key58[0], -1)
        row(key58[1], -1)
    return bytes(out)


def decrypt_ncm(data: bytes) -> DecodeResult:
    """网易云 NCM：支持 NCM_CORE_KEY 指定的另一套 AES core key。"""
    raw = os.environ.get("NCM_CORE_KEY", "")
    if not raw:
        raise DecryptError("未提供 NCM_CORE_KEY")
    try:
        core = bytes.fromhex(raw)
    except ValueError:
        raise DecryptError("NCM_CORE_KEY 不是合法 hex")
    if len(core) != 16 or data[:8] != b"CTENFDAM":
        raise DecryptError("NCM 头部或密钥非法")
    if len(data) < 14:
        raise DecryptError("NCM 文件过短")

    from ..crypto.aes import AES128ECB, pkcs7_unpad
    from .ncm import build_key_box

    off = 10
    key_len = struct.unpack("<I", data[off:off + 4])[0]
    off += 4
    if off + key_len > len(data):
        raise DecryptError("NCM 密钥块越界")
    key_raw = bytes(b ^ 0x64 for b in data[off:off + key_len])
    off += key_len
    try:
        plain = pkcs7_unpad(AES128ECB(core).decrypt(key_raw))
    except Exception as exc:
        raise DecryptError(f"NCM 密钥解密失败: {exc}")
    if not plain.startswith(b"neteasecloudmusic"):
        raise DecryptError("NCM 密钥前缀不匹配")
    key = plain[17:]

    meta_len = struct.unpack("<I", data[off:off + 4])[0]
    off += 4 + meta_len
    if off + 13 > len(data):
        raise DecryptError("NCM 封面块越界")
    cover_len = struct.unpack("<I", data[off + 9:off + 13])[0]
    off += 13 + cover_len
    if off > len(data):
        raise DecryptError("NCM 音频偏移越界")

    box = build_key_box(key)
    audio = bytes(box[i & 0xFF] ^ data[off + i] for i in range(len(data) - off))
    return DecodeResult(data=audio)


def decrypt_kwm_v1(data: bytes) -> DecodeResult:
    """酷我 KWM v1: 32 字节基础密钥与资源 ID 的十进制数字异或。"""
    raw = os.environ.get("KWM_V1_KEY", "")
    if not raw:
        raise DecryptError("未提供 KWM_V1_KEY")
    try:
        key = bytes.fromhex(raw)
    except ValueError:
        raise DecryptError("KWM_V1_KEY 不是合法 hex")
    if len(key) != 32 or len(data) < 0x400:
        raise DecryptError("KWM v1 密钥或文件长度非法")
    rid = struct.unpack("<I", data[0x18:0x1C])[0]
    digits = str(rid).encode("ascii")
    mask = bytes(a ^ digits[i % len(digits)] for i, a in enumerate(key))
    audio = bytes(data[0x400 + i] ^ mask[i % 32] for i in range(len(data) - 0x400))
    return DecodeResult(data=audio)


def support_qmc1_static() -> bool:
    return bool(os.environ.get("QMC1_KEY"))
