"""
Audio conversion pipeline for WotR voice mod files.

Supported conversions:
  - MP3 → WAV (16-bit PCM, via ffmpeg)
  - WAV → WEM (Wwise Vorbis, via WwiseConsole.exe — preferred)
  - WAV → OGG → WEM (libvorbis fallback — may not play in-game)
  - WEM → OGG (via ww2ogg + revorb, for in-app preview playback)

External tools required in tools/:
  ffmpeg.exe, ww2ogg.exe, revorb.exe (plus ww2ogg packed_codebooks .bin file)

WwiseConsole.exe is auto-detected from the standard Audiokinetic install path.
"""

from __future__ import annotations

import shutil
import struct
import subprocess
from pathlib import Path

from core.paths import get_base_dir

_TOOLS_DIR = get_base_dir() / "tools"

# ww2ogg packed codebooks file shipped alongside ww2ogg.exe
_PACKED_CODEBOOKS = _TOOLS_DIR / "packed_codebooks_aoTuV_603.bin"

# ---------------------------------------------------------------------------
# Wwise auto-detection
# ---------------------------------------------------------------------------

# Standard install root — WwiseConsole may be in any versioned subfolder
_AUDIOKINETIC_ROOT = Path(r"C:\Audiokinetic")
_WWISE_CONSOLE_GLOB = "Wwise*/Authoring/x64/Release/bin/WwiseConsole.exe"
_WWISE_PROJECT_NAME = "WotrVoiceMod"


def find_wwise_console() -> Path | None:
    """Return the path to WwiseConsole.exe, or None if Wwise is not installed."""
    if not _AUDIOKINETIC_ROOT.is_dir():
        return None
    matches = sorted(_AUDIOKINETIC_ROOT.glob(_WWISE_CONSOLE_GLOB), reverse=True)
    return matches[0] if matches else None


def _get_or_create_wwise_project(project_dir: Path) -> Path:
    """
    Return path to a minimal Wwise project (.wproj), creating it if needed.
    The project folder must have the same name as the .wproj file.
    """
    proj_folder = project_dir / _WWISE_PROJECT_NAME
    wproj = proj_folder / f"{_WWISE_PROJECT_NAME}.wproj"
    if not wproj.is_file():
        console = find_wwise_console()
        if console is None:
            raise ConversionError("WwiseConsole.exe not found — cannot create Wwise project.")
        # Remove a stale project folder (from a previous failed attempt) so
        # WwiseConsole doesn't refuse with "project already exists".
        if proj_folder.exists() and not wproj.is_file():
            shutil.rmtree(proj_folder, ignore_errors=True)
        # Ensure the parent directory exists; WwiseConsole creates proj_folder itself.
        proj_folder.parent.mkdir(parents=True, exist_ok=True)
        result = subprocess.run(
            [str(console), "create-new-project", str(wproj), "--platform", "Windows"],
            capture_output=True, text=True,
        )
        # Exit 1 is also returned when the project already exists — treat as
        # success as long as the .wproj file is present.
        if not wproj.is_file():
            raise ConversionError(
                f"Failed to create Wwise project at {wproj}.\n"
                f"stdout: {result.stdout.strip()}\nstderr: {result.stderr.strip()}"
            )
    return wproj


class ConversionError(Exception):
    """Raised when any audio conversion step fails."""


# ---------------------------------------------------------------------------
# Internal helpers
# ---------------------------------------------------------------------------

def _get_tool(name: str) -> Path:
    """Return path to a bundled tool exe, raising FileNotFoundError if absent."""
    p = _TOOLS_DIR / name
    if not p.is_file():
        raise FileNotFoundError(f"{name} not found. Place it in: {_TOOLS_DIR}")
    return p


def _run(cmd: list[str], error_prefix: str) -> None:
    """Run a subprocess command, raising ConversionError on non-zero exit."""
    result = subprocess.run(cmd, capture_output=True, text=True)
    if result.returncode != 0:
        raise ConversionError(
            f"{error_prefix} exited with code {result.returncode}.\n"
            f"stderr: {result.stderr.strip()}"
        )


# ---------------------------------------------------------------------------
# Forward-direction: MP3 → WEM  (what we use for the user's source files)
# ---------------------------------------------------------------------------

def mp3_to_wav(mp3_path: str | Path, output_dir: str | Path, lufs: float = -14.0) -> Path:
    """
    Convert an MP3 file to 16-bit PCM WAV using ffmpeg.

    Args:
        mp3_path:   Source .mp3 file.
        output_dir: Directory to write the output .wav into.

    Returns:
        Path to the produced .wav file.

    Raises:
        FileNotFoundError: If mp3_path or ffmpeg.exe is missing.
        ConversionError:   If ffmpeg exits with a non-zero code.
    """
    mp3_path = Path(mp3_path)
    if not mp3_path.is_file():
        raise FileNotFoundError(f"MP3 source not found: {mp3_path}")

    ffmpeg = _get_tool("ffmpeg.exe")
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    wav_path = output_dir / (mp3_path.stem + ".wav")

    _run(
        [
            str(ffmpeg), "-y",
            "-i", str(mp3_path),
            "-ar", "44100",       # 44.1 kHz sample rate
            "-ac", "1",           # mono (WotR voice lines are mono)
            "-sample_fmt", "s16", # 16-bit PCM
            # Normalize to -14 LUFS (typical game voice level) so custom
            # voice lines aren't quieter than the original game audio.
            "-af", f"loudnorm=I={lufs:.1f}:TP=0:LRA=11",
            str(wav_path),
        ],
        "ffmpeg (mp3→wav)",
    )

    if not wav_path.is_file():
        raise ConversionError(f"ffmpeg produced no output at: {wav_path}")
    return wav_path


def wav_to_wem_wwise(wav_path: str | Path, output_path: str | Path, project_dir: str | Path) -> Path:
    """
    Convert a WAV file to a proper Wwise Vorbis WEM using WwiseConsole.exe.

    This produces WEM files that are correctly encoded for the Wwise runtime
    in-game, unlike the libvorbis fallback path.

    Args:
        wav_path:    Source .wav file (44100 Hz mono 16-bit PCM recommended).
        output_path: Destination .wem file path.
        project_dir: Scratch directory where the reusable Wwise project lives.

    Returns:
        Path to the produced .wem file.

    Raises:
        ConversionError: If WwiseConsole is unavailable or conversion fails.
    """
    console = find_wwise_console()
    if console is None:
        raise ConversionError(
            "WwiseConsole.exe not found. Install Wwise 2019.x from audiokinetic.com "
            "to enable proper in-game audio encoding."
        )

    wav_path = Path(wav_path)
    output_path = Path(output_path)
    project_dir = Path(project_dir)

    # Always store the Wwise project in a stable location so it only needs
    # to be created once (not on every build when temp dirs change).
    wwise_project_dir = _TOOLS_DIR / "wwise_project"
    wproj = _get_or_create_wwise_project(wwise_project_dir)

    wem_out_dir = project_dir / "wwise_wem_out"
    wem_out_dir.mkdir(parents=True, exist_ok=True)

    # Destination stem used in .wsources — WwiseConsole appends .wem
    dest_stem = output_path.stem

    wsources_xml = (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        f'<ExternalSourcesList SchemaVersion="1" Root="{wav_path.parent}">\n'
        f'    <Source Path="{wav_path.name}" Conversion="Vorbis Quality High" '
        f'Destination="{dest_stem}"/>\n'
        '</ExternalSourcesList>\n'
    )
    wsources_path = project_dir / f"{dest_stem}.wsources"
    wsources_path.write_text(wsources_xml, encoding="utf-8")

    result = subprocess.run(
        [
            str(console),
            "convert-external-source", str(wproj),
            "--source-file", str(wsources_path),
            "--output", str(wem_out_dir),
        ],
        capture_output=True, text=True,
    )

    if result.returncode != 0:
        raise ConversionError(
            f"WwiseConsole conversion failed.\n"
            f"stdout: {result.stdout.strip()}\nstderr: {result.stderr.strip()}"
        )

    produced = wem_out_dir / "Windows" / f"{dest_stem}.wem"
    if not produced.is_file():
        raise ConversionError(f"WwiseConsole produced no WEM at: {produced}")

    output_path.parent.mkdir(parents=True, exist_ok=True)
    shutil.move(str(produced), str(output_path))
    wsources_path.unlink(missing_ok=True)
    return output_path


def wav_to_ogg(wav_path: str | Path, output_dir: str | Path) -> Path:
    """
    Convert a WAV file to OGG Vorbis using ffmpeg.

    Args:
        wav_path:   Source .wav file.
        output_dir: Directory to write the output .ogg into.

    Returns:
        Path to the produced .ogg file.

    Raises:
        FileNotFoundError: If wav_path or ffmpeg.exe is missing.
        ConversionError:   If ffmpeg exits with a non-zero code.
    """
    wav_path = Path(wav_path)
    if not wav_path.is_file():
        raise FileNotFoundError(f"WAV source not found: {wav_path}")

    ffmpeg = _get_tool("ffmpeg.exe")
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    ogg_path = output_dir / (wav_path.stem + ".ogg")

    _run(
        [
            str(ffmpeg), "-y",
            "-i", str(wav_path),
            "-c:a", "libvorbis",
            "-q:a", "6",  # quality level ~192 kbps — sufficient for voice
            str(ogg_path),
        ],
        "ffmpeg (wav→ogg)",
    )

    if not ogg_path.is_file():
        raise ConversionError(f"ffmpeg produced no output at: {ogg_path}")
    return ogg_path


def ogg_to_wem(ogg_path: str | Path, output_path: str | Path) -> Path:
    """
    Wrap an OGG Vorbis file into a WEM container.

    WotR voice WEMs use Wwise's "Vorbis" codec, which stores a standard OGG
    stream with a RIFF wrapper.  The structure is:

        RIFF <total_size:u32LE> WAVE
          fmt  <16:u32LE> <wwise_vorbis_fmt_block:16 bytes>
          data <ogg_size:u32LE> <ogg_bytes>

    The fmt block content is fixed for Vorbis voice lines and was determined
    by inspecting multiple extracted WotR WEMs.

    Args:
        ogg_path:    Source .ogg file.
        output_path: Destination .wem file path.

    Returns:
        Path to the produced .wem file.

    Raises:
        FileNotFoundError: If ogg_path is missing.
        ConversionError:   If writing fails.
    """
    ogg_path = Path(ogg_path)
    if not ogg_path.is_file():
        raise FileNotFoundError(f"OGG source not found: {ogg_path}")

    ogg_data = ogg_path.read_bytes()
    ogg_size = len(ogg_data)

    # Wwise Vorbis fmt chunk (exactly 16 bytes):
    #   codec_id    : u16  = 0xFFFF (Wwise Vorbis)
    #   channels    : u16  = 1      (mono)
    #   sample_rate : u32  = 44100
    #   avg_bytes   : u32  = 0      (VBR, unused)
    #   block_align : u16  = 0
    #   bits        : u16  = 0
    # Format: H H I I H H  → 2+2+4+4+2+2 = 16 bytes
    fmt_data = struct.pack(
        "<HHIIHH",
        0xFFFF,  # codec id: Wwise Vorbis
        1,       # channels
        44100,   # sample rate
        0,       # avg bytes/sec (VBR)
        0,       # block align
        0,       # bits per sample
    )

    # Build RIFF chunks
    fmt_chunk = b"fmt " + struct.pack("<I", 16) + fmt_data
    data_chunk = b"data" + struct.pack("<I", ogg_size) + ogg_data

    riff_body = b"WAVE" + fmt_chunk + data_chunk
    riff_header = b"RIFF" + struct.pack("<I", len(riff_body))
    wem_bytes = riff_header + riff_body

    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)

    try:
        output_path.write_bytes(wem_bytes)
    except OSError as exc:
        raise ConversionError(f"Failed to write WEM file: {exc}") from exc

    return output_path


def audio_to_wem(src_path: str | Path, output_path: str | Path, temp_dir: str | Path, lufs: float = -7.0) -> Path:
    """
    Full pipeline: audio file → WAV → WEM.

    Accepts any format supported by ffmpeg (MP3, WAV, OGG, FLAC, M4A, AAC, etc.).
    WAV inputs skip the ffmpeg decode step and go straight to WEM encoding.
    Uses WwiseConsole for WEM encoding when Wwise is installed (produces
    correct in-game audio). Falls back to libvorbis wrapping if Wwise is
    not available (audio may not play in-game).

    Args:
        src_path:    Source audio file.
        output_path: Destination .wem file path (must have the correct numeric
                     filename, e.g. "123456789.wem").
        temp_dir:    Scratch directory for intermediate files and Wwise project.
        lufs:        Loudness normalisation target (ignored for WAV inputs).

    Returns:
        Path to the produced .wem file (same as output_path).

    Raises:
        FileNotFoundError: If src_path or any required tool is missing.
        ConversionError:   If any pipeline stage fails.
    """
    src_path = Path(src_path)
    temp_dir = Path(temp_dir)
    temp_dir.mkdir(parents=True, exist_ok=True)

    if src_path.suffix.lower() == ".wav":
        wav_path = src_path  # already PCM, skip ffmpeg decode
    else:
        wav_path = mp3_to_wav(src_path, temp_dir, lufs=lufs)

    if find_wwise_console() is not None:
        return wav_to_wem_wwise(wav_path, output_path, temp_dir)
    else:
        # Fallback — produces WEM that may not decode correctly in-game
        ogg_path = wav_to_ogg(wav_path, temp_dir)
        return ogg_to_wem(ogg_path, output_path)


def mp3_to_wem(src_path: str | Path, output_path: str | Path, temp_dir: str | Path, lufs: float = -7.0) -> Path:
    """Alias for audio_to_wem — retained for backwards compatibility."""
    return audio_to_wem(src_path, output_path, temp_dir, lufs=lufs)


# ---------------------------------------------------------------------------
# Reverse-direction: WEM → OGG  (for in-app preview of extracted game audio)
# ---------------------------------------------------------------------------

def _try_extract_ogg_from_wem(wem_path: Path, ogg_path: Path) -> bool:
    """
    Fallback: try to pull a raw OGG stream out of a RIFF WEM data chunk.

    This handles WEMs that were produced by our legacy libvorbis pipeline
    (ogg_to_wem), which stores a plain OGG bitstream in the RIFF data chunk.
    Returns True and writes the OGG file on success; returns False otherwise.
    """
    try:
        data = wem_path.read_bytes()
        if not data.startswith(b"RIFF"):
            return False
        # Walk RIFF chunks to find the "data" chunk
        pos = 12  # skip "RIFF <size> WAVE"
        while pos + 8 <= len(data):
            chunk_id = data[pos:pos + 4]
            chunk_size = int.from_bytes(data[pos + 4:pos + 8], "little")
            chunk_data = data[pos + 8: pos + 8 + chunk_size]
            if chunk_id == b"data" and chunk_data[:4] == b"OggS":
                ogg_path.write_bytes(chunk_data)
                return True
            pos += 8 + chunk_size + (chunk_size & 1)  # pad to even boundary
    except Exception:
        pass
    return False


def wem_to_ogg(wem_path: str | Path, output_dir: str | Path) -> Path:
    """
    Convert an extracted .wem file to .ogg for playback, using ww2ogg + revorb.

    Args:
        wem_path:   Source .wem file.
        output_dir: Directory to write the output .ogg into.

    Returns:
        Path to the produced .ogg file.

    Raises:
        FileNotFoundError: If wem_path or the required tools are missing.
        ConversionError:   If ww2ogg or revorb fails.
    """
    wem_path = Path(wem_path)
    if not wem_path.is_file():
        raise FileNotFoundError(f"WEM source not found: {wem_path}")

    ww2ogg = _get_tool("ww2ogg.exe")
    revorb = _get_tool("revorb.exe")

    if not _PACKED_CODEBOOKS.is_file():
        raise FileNotFoundError(
            f"ww2ogg packed codebooks not found. Place packed_codebooks_aoTuV_603.bin in: {_TOOLS_DIR}"
        )

    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)

    # ww2ogg writes its .ogg next to the input .wem by default; copy first
    wem_copy = output_dir / wem_path.name
    if wem_copy != wem_path:
        shutil.copy2(str(wem_path), str(wem_copy))

    ogg_path = output_dir / (wem_path.stem + ".ogg")

    try:
        _run(
            [
                str(ww2ogg),
                str(wem_copy),
                "--pcb", str(_PACKED_CODEBOOKS),
            ],
            "ww2ogg",
        )
    except ConversionError:
        # ww2ogg can't decode this WEM (e.g. built by our legacy libvorbis
        # pipeline).  Try pulling the raw OGG from the RIFF data chunk.
        if not _try_extract_ogg_from_wem(wem_copy, ogg_path):
            raise
        # Fallback succeeded — skip revorb (the OGG is already a valid stream)
        if wem_copy != wem_path and wem_copy.exists():
            wem_copy.unlink()
        return ogg_path

    if not ogg_path.is_file():
        raise ConversionError(f"ww2ogg produced no output at: {ogg_path}")

    _run([str(revorb), str(ogg_path)], "revorb")

    # Clean up the copied wem if we made one
    if wem_copy != wem_path and wem_copy.exists():
        wem_copy.unlink()

    return ogg_path


def batch_wem_to_ogg(wem_dir: str | Path, output_dir: str | Path) -> list[Path]:
    """
    Convert all .wem files in wem_dir to .ogg files in output_dir.

    Files that fail conversion are skipped with a warning printed to stderr;
    successful results are returned in the same order as input files.

    Returns:
        List of produced .ogg file paths.
    """
    import sys

    wem_dir = Path(wem_dir)
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)

    wem_files = sorted(wem_dir.glob("*.wem"))
    results: list[Path] = []

    for wem in wem_files:
        try:
            ogg = wem_to_ogg(wem, output_dir)
            results.append(ogg)
        except (ConversionError, FileNotFoundError) as exc:
            print(f"WARNING: skipping {wem.name}: {exc}", file=sys.stderr)

    return results
