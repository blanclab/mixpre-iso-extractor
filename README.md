# MixPre ISO Extractor

MixPre ISO Extractor is a small Windows/Python utility for extracting useful stems
from Sound Devices MixPre polyWAV recordings.

It takes a folder of MixPre WAV files, reads them in filename order, concatenates
them, then creates one WAV file per configured stem.

## What It Produces

Default output folder:

```text
piste extraite
```

Default stems:

- `MixLR.wav`: Mix L + Mix R as stereo
- `VOIX.wav`: voice channel as mono
- `NTG.wav`: NTG/parabolic mic channel as mono
- `HOOT_LR.wav`: HOOT L + HOOT R as stereo
- `GUEST1.wav`: guest 1 as mono
- `GUEST2.wav`: guest 2 as mono

The original audio format is preserved when possible. For example, 24-bit /
48 kHz input stays 24-bit / 48 kHz in the extracted files.

## Requirements

- Windows
- Python 3.10 or newer
- `ffmpeg` available in the system PATH, or selected manually in the interface

If `ffmpeg` is missing, the graphical interface can launch a `winget`
installation.

## Quick Start

Double-click:

```text
lancer_mixpre_iso_extractor.bat
```

Or launch from PowerShell:

```powershell
powershell -ExecutionPolicy Bypass -File ".\lancer_mixpre_iso_extractor.ps1"
```

In the interface:

1. Select the folder containing the MixPre WAV files.
2. Check that `ffmpeg` is detected.
3. Keep `Gain` enabled if you want the default Hooter balance preset:
   `VOIX -10 dB`, `GUEST1 +5 dB`, `GUEST2 +5 dB`.
4. Optionally enable `Normaliser peak` to bring each extracted file to a target
   peak level such as `-3 dBFS`.
5. Click `Run extraction`.

## Command Line

```powershell
python ".\mixpre_iso_extractor.py" "D:\Mes WAV MixPre" --overwrite --gain
```

By default, output is written to:

```text
D:\Mes WAV MixPre\piste extraite
```

Optional peak normalization:

```powershell
python ".\mixpre_iso_extractor.py" "D:\Mes WAV MixPre" --overwrite --gain --normalize-peak-db -3
```

## Notes

- Input files are sorted by filename, so keep the original MixPre naming order.
- The tool expects polyWAV files with at least 8 channels.
- Peak normalization is not LUFS normalization, compression, or limiting. It only
  applies a global gain so the highest peak reaches the selected target.
- The default gain preset is a practical listening/editing preset. It does not
  reduce noise or change dynamics.

## Repository Scope

This repository publishes MixPre ISO Extractor. The original local working folder
may also contain companion scripts for MixPre cue markers, but those scripts are
not part of this public release unless added explicitly later.
