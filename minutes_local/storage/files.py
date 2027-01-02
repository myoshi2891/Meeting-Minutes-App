# minutes_local/storage/files.py
"""録音ファイルの原子的書き込み、sha256、WAV ヘッダ検証。"""
from __future__ import annotations

import errno
import hashlib
import os
import struct
import sys
import tempfile
from dataclasses import dataclass
from pathlib import Path

WAV_HEADER_BYTES = 44
WAV_SAMPLE_RATE = 16000
WAV_CHANNELS = 1
WAV_BITS = 16


class InvalidWavError(ValueError):
    pass


@dataclass(frozen=True)
class WavHeader:
    data_bytes: int
    sample_count: int


def sha256_hex(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


def parse_wav_header(data: bytes) -> WavHeader:
    """PCM16 / mono / 16kHz 固定仕様に準拠していなければ InvalidWavError。"""
    if len(data) < WAV_HEADER_BYTES:
        raise InvalidWavError(f"too short: {len(data)} bytes")
    if data[0:4] != b"RIFF" or data[8:12] != b"WAVE" or data[12:16] != b"fmt " or data[36:40] != b"data":
        raise InvalidWavError("missing RIFF/WAVE/fmt/data markers")
    riff_size, = struct.unpack_from("<I", data, 4)
    fmt_size, audio_format, channels, sample_rate, byte_rate, block_align, bits = struct.unpack_from("<IHHIIHH", data, 16)
    data_bytes, = struct.unpack_from("<I", data, 40)
    if fmt_size != 16 or audio_format != 1:
        raise InvalidWavError(f"not PCM (fmt_size={fmt_size}, format={audio_format})")
    if channels != WAV_CHANNELS or sample_rate != WAV_SAMPLE_RATE or bits != WAV_BITS:
        raise InvalidWavError(f"unexpected format ch={channels} sr={sample_rate} bits={bits}")
    if block_align != 2 or byte_rate != 32000:
        raise InvalidWavError("blockAlign/byteRate mismatch")
    if riff_size != 36 + data_bytes:
        raise InvalidWavError("riff size mismatch")
    if WAV_HEADER_BYTES + data_bytes != len(data):
        raise InvalidWavError(f"data size {data_bytes} != actual {len(data) - WAV_HEADER_BYTES}")
    if data_bytes == 0 or data_bytes % 2:
        raise InvalidWavError(f"empty or odd-sized PCM16 data: {data_bytes} bytes")
    return WavHeader(data_bytes=data_bytes, sample_count=data_bytes // 2)


def build_wav(pcm: bytes) -> bytes:
    """テストと FLAC 復元用。PCM16 LE バイト列に 44 バイトヘッダを付ける。"""
    data_bytes = len(pcm)
    header = b"RIFF" + struct.pack("<I", 36 + data_bytes) + b"WAVE" + b"fmt " + struct.pack(
        "<IHHIIHH", 16, 1, WAV_CHANNELS, WAV_SAMPLE_RATE, 32000, 2, WAV_BITS
    ) + b"data" + struct.pack("<I", data_bytes)
    return header + pcm


def chunk_relative_path(meeting_id: str, source: str, sequence_no: int) -> str:
    return f"recordings/{meeting_id}/{source}/{sequence_no:06d}.wav"


def sync_fd(fd: int) -> None:
    """fd の内容を、電源断でも失われないところまで書き出す。

    macOS の fsync は、記憶装置の書き込みキャッシュに渡すところまでしか待たない（man 2 fsync）。その先は F_FULLFSYNC で頼む。
    頼めないファイルシステム（ネットワーク共有など）では fsync までで成功とする。書き出しそのものの失敗は、どちらも呼び出し側へ上げる
    """
    os.fsync(fd)
    if sys.platform != "darwin":
        return
    import fcntl      # Windows には無い
    try:
        fcntl.fcntl(fd, fcntl.F_FULLFSYNC)
    except OSError as e:
        if e.errno not in (errno.EINVAL, errno.ENOTSUP, errno.ENOTTY):
            raise


def sync_directories(leaf: Path, top: Path) -> None:
    """leaf から親をたどって top まで（両端を含む。top は leaf の祖先か leaf 自身）のディレクトリを同期する。

    rename とディレクトリの作成は、それを載せているディレクトリを同期するまで、電源断で失われうる。失敗は呼び出し側へ上げる。
    同期の仕組みが無い環境では何もしない：Windows はディレクトリを開いて同期できず、EINVAL・ENOTSUP はファイルシステムが対応していない
    （どちらも、保存に失敗したわけではない）
    """
    if sys.platform.startswith("win"):
        return
    for directory in (leaf, *leaf.parents):
        fd = os.open(directory, os.O_RDONLY)
        try:
            sync_fd(fd)
        except OSError as e:
            if e.errno not in (errno.EINVAL, errno.ENOTSUP):
                raise
        finally:
            os.close(fd)
        if directory == top:
            return


def write_atomic(data_dir: Path, relative_path: str, data: bytes) -> Path:
    """書き込みごとに一意な {path}.{ランダム}.part に書き、fsync 後に rename し、ディレクトリを同期する（Phase 1 §12.1）。

    ディレクトリは、作ったかどうかを問わず data_dir まで同期する。作ったものだけにすると、同期に失敗した後のやり直し
    （ディレクトリは既にある）が、同期しないまま成功を返す
    """
    final = data_dir / relative_path
    final.parent.mkdir(parents=True, exist_ok=True)
    # 同時書き込みで一時ファイルを奪い合わないよう、書き込みごとに一意な .part を使う
    fd, part = tempfile.mkstemp(dir=final.parent, prefix=final.name + ".", suffix=".part")
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(data)
            f.flush()
            sync_fd(f.fileno())
        os.replace(part, final)
    except BaseException:
        Path(part).unlink(missing_ok=True)
        raise
    sync_directories(final.parent, data_dir)
    return final


def read_pcm(data_dir: Path, relative_path: str, expected_sha256: str | None = None) -> bytes:
    """WAV を読み、ヘッダ検証と sha256 照合を行い、PCM 本体を返す。"""
    path = data_dir / relative_path
    if not path.exists():
        raise InvalidWavError(f"file missing: {relative_path}")
    data = path.read_bytes()
    if expected_sha256 is not None and sha256_hex(data) != expected_sha256:
        raise InvalidWavError(f"sha256 mismatch: {relative_path}")
    parse_wav_header(data)
    return data[WAV_HEADER_BYTES:]
