# WotR Voice Mod Builder

A desktop GUI tool for creating custom voice mods for **Pathfinder: Wrath of the Righteous**.  
Assign your own audio files to in-game voice actions, encode them with proper Wwise Vorbis encoding, repack the soundbank, and install directly to the game — all without touching the command line.

---

## Features

- Loads all 18 bundled voice profile mappings (male & female, all personality types)
- Drag-and-drop audio file assignment onto voice action slots
- Supports **MP3, WAV, OGG, FLAC, M4A, AAC** as source audio, plus pre-encoded **WEM**
- Preview original game audio and your assigned files before building
- Auto-fill unassigned slots from a folder of audio files
- Adjustable loudness normalisation (LUFS target)
- Save/load work-in-progress sessions as `.json` project files
- One-click build and install; automatically backs up the original `.bnk`

---

## Requirements

### Python dependencies

```
pip install -r requirements.txt
```

| Package | Purpose |
|---------|---------|
| `PyQt6 >= 6.6.0` | GUI framework |
| `pyinstaller >= 6.0.0` | Building a standalone `.exe` (optional) |

### External tools — place in `tools/`

These binaries are **not** included in the repository and must be downloaded separately.

| File | Where to get it | Purpose |
|------|----------------|---------|
| `bnkextr.exe` | [github.com/eXpl0it3r/bnkextr](https://github.com/eXpl0it3r/bnkextr/releases) | Extracts `.wem` files from a `.bnk` soundbank |
| `ww2ogg.exe` + `packed_codebooks_aoTuV_603.bin` | [github.com/hcs64/ww2ogg](https://github.com/hcs64/ww2ogg/releases/tag/0.24) | Converts extracted WEM → OGG for in-app preview |
| `revorb.exe` | [yirkha.fud.cz/progs/foobar2000/revorb.exe](http://yirkha.fud.cz/progs/foobar2000/revorb.exe) | Post-processes ww2ogg output for proper seeking |
| `ffmpeg.exe` | [ffmpeg.org/download.html](https://ffmpeg.org/download.html) (Windows build) | Decodes source audio (MP3, WAV, OGG, FLAC, M4A, AAC) to WAV with loudness normalisation |
| `soundbank.py` | [github.com/t1f7/soundbank-editor](https://github.com/t1f7/soundbank-editor) (`soundbank.py` file only) | Repacks WEM files back into a `.bnk` soundbank |

### Wwise — required for WEM encoding

Without Wwise the build falls back to a non-functional WEM format that will be **silent in-game**.

1. Register for a free account at [audiokinetic.com](https://www.audiokinetic.com/en/download/)
2. Download the **Wwise Launcher** and install **Wwise 2019.2.x** with the **Authoring** component
3. That's it — the tool auto-detects `WwiseConsole.exe` at:
   ```
   C:\Audiokinetic\Wwise<version>\Authoring\x64\Release\bin\WwiseConsole.exe
   ```
   A reusable Wwise project is created automatically on first build at `tools/wwise_project/`.

---

## Usage

### Running from source

```powershell
py -3 main.py
```

### Building a standalone executable

```powershell
py -3 -m PyInstaller build.spec --noconfirm
```

Output is in `dist\WotrVoiceModBuilder\WotrVoiceModBuilder.exe`.  
The `tools\` and `mappings\` folders are bundled automatically.

---

## Step-by-step workflow

1. **Set Game Dir** — point to your WotR installation root (use *GOG Default* if applicable)
2. **Select Voice Profile** — choose the personality that matches your character
3. **Load Mapping CSV** — pick the matching CSV from the dropdown or browse for a custom one
4. **Extract** — extracts all WEM files from the game's soundbank and generates OGG previews
5. **Assign audio files** — drag files onto rows, or use *Auto-fill Unassigned* for bulk assignment
   - Accepted formats: **MP3, WAV, OGG, FLAC, M4A, AAC, WEM**
   - Click **Original ▶** to hear the original game line
   - Click **MP3 ▶** to preview your assigned file
   - Click a **Duplicate** cell to copy the assignment from the row above
6. *(Optional)* **Save Progress** — saves your assignments to a `.json` file to resume later
7. **Set Volume (LUFS)** — adjust loudness normalisation target (default -7; more negative = quieter)
8. **Build Mod** — encodes all assigned audio files to Wwise Vorbis WEM and repacks the soundbank
9. **Install to Game** — copies the built `.bnk` to the game directory (original is backed up as `.bnk.bak`)

---

## Voice profile mappings

18 CSV mappings are bundled in `mappings/`, covering all vanilla WotR voice personalities:

| Gender | Profiles |
|--------|---------|
| Male | Aggressive, Brave, Confident, Grumpy, Madman, Optimist, Pious, Pragmatic, Reserved |
| Female | Aggressive, Brave, Carefree, Confident, Cunning, Madman, Pious, Pragmatic, Reserved |

Mappings sourced from the [Player Voices Mapped](https://www.nexusmods.com/pathfinderwrathoftherighteous/mods/558) mod on Nexus Mods, created by [DungeonDiving](https://www.nexusmods.com/profile/DungeonDiving). All credit for the voice action research goes to them.  
Custom CSVs with `Filename` / `Action` columns are also supported.

---

## Troubleshooting

| Symptom | Likely cause | Fix |
|---------|-------------|-----|
| *No Previews Generated* | ww2ogg / revorb / codebooks missing | Check all three files are in `tools/` |
| *Failed to create Wwise project* | Wwise not installed | Install Wwise 2019.2.x Authoring (see above) |
| Audio silent in-game | Wwise not installed at build time | Install Wwise, delete `tools/wwise_project/`, rebuild |
| Audio too quiet | LUFS target too low | Increase Volume (LUFS) value (e.g. -7 is a good default) |
| Soundbank repack fails | `soundbank.py` missing or wrong version | Re-download from the soundbank-editor repo |
