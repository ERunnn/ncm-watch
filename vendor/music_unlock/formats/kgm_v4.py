# -*- coding: utf-8 -*-
"""酷狗 KGM v4 解密（纯标准库移植）。

算法移植自 libparakeet（MIT, Jixun Wu），官方向量 `test_kgm_v4.kgm` 验证通过。

v4 与 v2/v3 的差别：密钥不再是文件内嵌的一张表，而是由两张外部密钥表
（slot key table / file key table）扩展而来——这两张表来自酷狗客户端的
`KGMusicV3.db`。因此解密需要：
  * slot key：每个 slot 4 字节，真实值从客户端 db 导出
  * 两张密钥表：从客户端 db 导出（vendor 内附带的是 libparakeet 测试用表）

本模块的密钥表默认取 vendor/music_unlock/assets/ 下的文件，也可以用环境变量
KGM_V4_SLOT_TABLE / KGM_V4_FILE_TABLE 指向本机导出的表；
slot key 列表用 KGM_V4_SLOT_KEYS 指定，格式 "1:309A5A,2:XXXX"（hex，逗号分隔）。
"""
from __future__ import annotations

import base64
import hashlib
import os
import struct
from pathlib import Path

from . import DecodeResult, DecryptError

_ASSETS = Path(__file__).resolve().parent.parent / "assets"

KGM_HEADER = bytes.fromhex("7CD532EB86027F4BA8AFA68E0FFF9914")
KGM_TEST_PLAIN = bytes.fromhex("3885ED92795FF84CB303614116A01D47")
VPR_HEADER = bytes.fromhex("0528BC96E9E45A4391AABDD07AF53631")
VPR_TEST_PLAIN = bytes.fromhex("1D5A05340C418D429C83926CAE16FE56")

_DIGEST_INDEXES = (
    0x05, 0x0E, 0x0D, 0x02, 0x0C, 0x0A, 0x0F, 0x0B, 0x03, 0x08, 0x05, 0x06,
    0x09, 0x04, 0x03, 0x07, 0x00, 0x0E, 0x0D, 0x06, 0x02, 0x0C, 0x0A, 0x0F,
    0x01, 0x0B, 0x08, 0x07, 0x09, 0x04, 0x01,
)
_DIGEST_SIZE = 31


def _hash_type4(data: bytes) -> bytes:
    digest = hashlib.md5(data).digest()
    return bytes(digest[i] for i in _DIGEST_INDEXES)


def _key_expansion(table: bytes, key: bytes) -> bytearray:
    md5_final = _hash_type4(key)
    size = 4 * (_DIGEST_SIZE - 1) * (len(table) - 1)
    out = bytearray(size)
    p = 0
    for i in range(1, _DIGEST_SIZE):
        temp1 = i * md5_final[i]
        for j in range(1, len(table)):
            temp = (temp1 * j * table[j]) & 0xFFFFFFFF
            out[p] = (temp >> 0) & 0xFF
            out[p + 1] = (temp >> 24) & 0xFF
            out[p + 2] = (temp >> 16) & 0xFF
            out[p + 3] = (temp >> 8) & 0xFF
            p += 4
    return out


def _xor_u32_bytes(value: int) -> int:
    return ((value >> 24) ^ (value >> 16) ^ (value >> 8) ^ value) & 0xFF


def _load_tables() -> tuple[bytes, bytes]:
    slot_path = Path(os.environ.get("KGM_V4_SLOT_TABLE",
                                   _ASSETS / "kgm_v4_slotkey_table.bin"))
    file_path = Path(os.environ.get("KGM_V4_FILE_TABLE",
                                    _ASSETS / "kgm_v4_filekey_table.bin"))
    try:
        return slot_path.read_bytes(), file_path.read_bytes()
    except OSError as exc:
        raise DecryptError(f"缺少 KGM v4 密钥表: {exc}") from exc


def _load_slot_keys() -> dict[int, bytes]:
    """slot id -> 4-byte slot key. Real values come from the client's db."""
    raw = os.environ.get("KGM_V4_SLOT_KEYS", "")
    keys: dict[int, bytes] = {}
    if raw:
        for item in raw.split(","):
            item = item.strip()
            if not item or ":" not in item:
                continue
            slot, _, hexval = item.partition(":")
            try:
                keys[int(slot)] = bytes.fromhex(hexval)
            except ValueError:
                continue
    return keys


def decrypt_kgm_v4(data: bytes) -> DecodeResult:
    """Decrypt a KGM file whose crypto_version is 4."""
    if len(data) < 0x2C + 16:
        raise DecryptError("KGM 文件过短")
    magic = data[:16]
    if magic == KGM_HEADER:
        plain_test = KGM_TEST_PLAIN
    elif magic == VPR_HEADER:
        plain_test = VPR_TEST_PLAIN
    else:
        raise DecryptError("KGM 魔数不匹配")

    offset_to_data, crypto_version, key_slot = struct.unpack_from("<III", data, 0x10)
    if crypto_version != 4:
        raise DecryptError(f"不是 KGM v4（version={crypto_version}）")

    slot_keys = _load_slot_keys()
    slot_key = slot_keys.get(key_slot)
    if slot_key is None:
        raise DecryptError(
            f"缺少 slot {key_slot} 的密钥；请从酷狗客户端导出后设置 KGM_V4_SLOT_KEYS")

    slot_table, file_table = _load_tables()
    slot_md5 = hashlib.md5(slot_key).digest()
    slot_b64 = base64.b64encode(slot_md5.hex().encode("ascii"))
    slot_expanded = _key_expansion(slot_table, slot_b64)
    file_expanded = _key_expansion(file_table, data[0x2C:0x2C + 16])

    slot_len = len(slot_expanded)
    file_len = len(file_expanded)

    def decrypt_block(buf: bytearray, offset: int) -> None:
        slot_i = offset % slot_len
        file_i = (offset // slot_len) % file_len
        for i in range(len(buf)):
            v = buf[i]
            v ^= file_expanded[file_i]
            v ^= (v << 4) & 0xFF
            v ^= slot_expanded[slot_i]
            v ^= _xor_u32_bytes(offset + i)
            buf[i] = v & 0xFF
            slot_i += 1
            if slot_i == slot_len:
                slot_i = 0
                file_i += 1

    # self-check with the header's decryption test data
    test = bytearray(data[0x1C:0x1C + 16])
    decrypt_block(test, 0)
    if bytes(test) != plain_test:
        raise DecryptError("KGM v4 校验失败（slot key 或密钥表不匹配）")

    if offset_to_data >= len(data):
        raise DecryptError("KGM 数据偏移越界")
    out = bytearray(data[offset_to_data:])
    decrypt_block(out, 0)
    return DecodeResult(data=bytes(out))
