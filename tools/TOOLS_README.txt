# Place the following executables in this directory:
#
#   bnkextr.exe
#     Source: https://github.com/eXpl0it3r/bnkextr/releases
#     Used to extract .wem files from a .bnk soundbank.
#
#   ww2ogg.exe  +  packed_codebooks_aoTuV_603.bin
#     Source: https://github.com/hcs64/ww2ogg/releases/tag/0.24
#     Used to convert extracted .wem (Wwise Vorbis) files to .ogg for in-app
#     preview playback.
#
#   revorb.exe
#     Source: http://yirkha.fud.cz/progs/foobar2000/revorb.exe
#     Post-processes .ogg files produced by ww2ogg for proper seeking.
#
#   ffmpeg.exe
#     Source: https://ffmpeg.org/download.html  (Windows build)
#     Decodes source audio (MP3, WAV, OGG, FLAC, M4A, AAC) to WAV with
#     loudness normalisation before Wwise encoding.
#
#   soundbank.py
#     Source: https://github.com/t1f7/soundbank-editor  (soundbank.py file)
#     Used to repack .wem files back into the original .bnk.
#
# ---------------------------------------------------------------------------
# WWISE (required for encoding -- NOT placed in this folder)
# ---------------------------------------------------------------------------
#
#   Wwise 2019.2.x
#     Source: https://www.audiokinetic.com/en/download/
#     Register for a free account, download the Wwise launcher, then install
#     Wwise version 2019.2.x with the "Authoring" component.
#
#     The tool auto-detects WwiseConsole.exe at:
#       C:\Audiokinetic\Wwise<version>\Authoring\x64\Release\bin\WwiseConsole.exe
#
#     WwiseConsole is used for WAV -> WEM (Wwise Vorbis) encoding, which
#     produces audio that the game's runtime can actually decode.  Without
#     Wwise installed the build falls back to a libvorbis-wrapped WEM that
#     will likely be silent in-game.
#
#     A reusable Wwise project is created automatically on first build at:
#       tools/wwise_project/WotrVoiceMod/WotrVoiceMod.wproj
#
# ---------------------------------------------------------------------------
# None of the tools/executables above are included in the repository.
# The application will raise FileNotFoundError at runtime if any are missing.
