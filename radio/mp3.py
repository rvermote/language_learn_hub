"""Join edge-tts clips and silence into one mp3 without re-encoding.

edge-tts always returns constant-bitrate MPEG-2 Layer III at 48 kbps, 24 kHz, mono: 144-byte
frames of 24 ms each, no tags, and every clip starts without referencing earlier frames. Such
clips can simply be concatenated, and silence is a run of empty frames of the same format.
"""
from pathlib import Path

HEADER = bytes.fromhex("fff364c4")   # MPEG-2 Layer III, 48 kbps, 24 kHz, mono
FRAME_BYTES = 144
FRAME_SECONDS = 576 / 24000          # 24 ms
SILENT_FRAME = HEADER + bytes(FRAME_BYTES - len(HEADER))  # no audio data = silence


def check(clip: bytes, name: str = "clip") -> bytes:
    if clip[:3] != HEADER[:3] or len(clip) % FRAME_BYTES:
        raise ValueError(f"{name} is not 48 kbps / 24 kHz mono mp3; edge-tts output format may have changed")
    return clip


def duration(data: bytes) -> float:
    return len(data) // FRAME_BYTES * FRAME_SECONDS


def silence(seconds: float) -> bytes:
    return SILENT_FRAME * round(seconds / FRAME_SECONDS)


def _info_frame(audio_bytes: int) -> bytes:
    """'Info' frame telling players the exact length, so duration and seeking are right."""
    frames, size = audio_bytes // FRAME_BYTES + 1, audio_bytes + FRAME_BYTES
    body = HEADER + bytes(9) + b"Info" + (3).to_bytes(4, "big") + frames.to_bytes(4, "big") + size.to_bytes(4, "big")
    return body.ljust(FRAME_BYTES, b"\0")


def _id3(**tags: str) -> bytes:
    """Minimal ID3v2.3 tag (TIT2 title, TALB album, TPE1 artist, TRCK track)."""
    frames = b""
    for frame_id, text in tags.items():
        data = b"\x01" + text.encode("utf-16")  # UTF-16 with BOM
        frames += frame_id.encode() + len(data).to_bytes(4, "big") + b"\0\0" + data
    size = len(frames)
    synchsafe = bytes((size >> shift) & 0x7F for shift in (21, 14, 7, 0))
    return b"ID3\x03\x00\x00" + synchsafe + frames


def write(path: Path, audio: bytes, title: str, track: int) -> None:
    tags = {"TIT2": title, "TALB": "Korean Radio", "TPE1": "Korean Radio", "TRCK": str(track)}
    tmp = path.with_suffix(".part")
    tmp.write_bytes(_id3(**tags) + _info_frame(len(audio)) + audio)
    tmp.replace(path)
