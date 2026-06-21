#!/usr/bin/env python3
"""MixPre ISO Extractor: extract polyWAV tracks into concatenated stem WAV files."""

from __future__ import annotations

import argparse
import os
import re
import shutil
import struct
import subprocess
import tempfile
from dataclasses import dataclass
from pathlib import Path


DEFAULT_OUTPUT_FOLDER_NAME = "piste extraite"

STEMS = [
    ("MixLR", "stereo|c0=c0|c1=c1"),
    ("VOIX", "mono|c0=c2"),
    ("NTG", "mono|c0=c3"),
    ("HOOT_LR", "stereo|c0=c4|c1=c5"),
    ("GUEST1", "mono|c0=c6"),
    ("GUEST2", "mono|c0=c7"),
]

DEFAULT_STEM_GAINS_DB = {
    "MixLR": 0.0,
    "VOIX": -10.0,
    "NTG": 0.0,
    "HOOT_LR": 0.0,
    "GUEST1": 5.0,
    "GUEST2": 5.0,
}

COMMON_FFMPEG_PATHS = [
    Path(r"C:\ffmpeg\bin\ffmpeg.exe"),
    Path(r"C:\Program Files\ffmpeg\bin\ffmpeg.exe"),
    Path(r"C:\Program Files (x86)\ffmpeg\bin\ffmpeg.exe"),
]

MAX_VOLUME_RE = re.compile(r"max_volume:\s+(-?inf|-?\d+(?:\.\d+)?) dB")


@dataclass
class WavInfo:
    path: Path
    channels: int
    sample_rate: int
    bits_per_sample: int
    data_size: int
    track_names: list[str]

    @property
    def duration_seconds(self) -> float:
        bytes_per_sample_frame = self.channels * (self.bits_per_sample // 8)
        if bytes_per_sample_frame <= 0 or self.sample_rate <= 0:
            return 0.0
        return self.data_size / bytes_per_sample_frame / self.sample_rate


def collect_wav_paths(input_dir: Path) -> list[Path]:
    paths = sorted(
        path
        for path in input_dir.iterdir()
        if path.is_file()
        and path.suffix.lower() == ".wav"
        and not path.name.startswith("._")
    )
    return paths


def decode_text(raw: bytes) -> str:
    for encoding in ("utf-8", "cp1252", "latin-1"):
        try:
            return raw.decode(encoding, errors="ignore")
        except UnicodeDecodeError:
            continue
    return raw.decode("latin-1", errors="ignore")


def parse_ixml_track_names(payload: bytes) -> list[str]:
    text = decode_text(payload)
    names = re.findall(r"<NAME>(.*?)</NAME>", text, flags=re.IGNORECASE | re.DOTALL)
    return [" ".join(name.split()) for name in names]


def parse_wav_info(path: Path) -> WavInfo:
    with path.open("rb") as handle:
        header = handle.read(12)
        if len(header) != 12 or header[:4] != b"RIFF" or header[8:12] != b"WAVE":
            raise ValueError(f"{path.name} is not a standard RIFF/WAVE file.")

        channels: int | None = None
        sample_rate: int | None = None
        bits_per_sample: int | None = None
        data_size: int | None = None
        track_names: list[str] = []

        while True:
            chunk_header = handle.read(8)
            if len(chunk_header) < 8:
                break
            chunk_id = chunk_header[:4]
            chunk_size = struct.unpack("<I", chunk_header[4:])[0]
            chunk_start = handle.tell()

            if chunk_id == b"fmt ":
                payload = handle.read(min(chunk_size, 40))
                if len(payload) < 16:
                    raise ValueError(f"{path.name} has an invalid fmt chunk.")
                audio_format, channels, sample_rate, _byte_rate, _block_align, bits_per_sample = struct.unpack(
                    "<HHIIHH", payload[:16]
                )
                if audio_format != 1:
                    raise ValueError(f"{path.name} is not PCM audio.")
            elif chunk_id == b"data":
                data_size = chunk_size
            elif chunk_id == b"iXML":
                payload = handle.read(chunk_size)
                track_names = parse_ixml_track_names(payload)

            handle.seek(chunk_start + chunk_size + (chunk_size % 2))

        if channels is None or sample_rate is None or bits_per_sample is None or data_size is None:
            raise ValueError(f"{path.name} is missing required WAV chunks.")

        return WavInfo(
            path=path,
            channels=channels,
            sample_rate=sample_rate,
            bits_per_sample=bits_per_sample,
            data_size=data_size,
            track_names=track_names,
        )


def find_ffmpeg(explicit_path: str | None = None) -> str:
    if explicit_path:
        path = Path(explicit_path)
        if path.is_file():
            return str(path)
        raise FileNotFoundError(f"ffmpeg introuvable: {path}")

    command_path = shutil.which("ffmpeg")
    if command_path:
        return command_path

    for path in COMMON_FFMPEG_PATHS:
        if path.is_file():
            return str(path)

    raise FileNotFoundError(
        "ffmpeg est introuvable. Installe ffmpeg ou indique son chemin dans l'interface."
    )


def codec_for_bits(bits_per_sample: int) -> str:
    if bits_per_sample == 16:
        return "pcm_s16le"
    if bits_per_sample == 24:
        return "pcm_s24le"
    if bits_per_sample == 32:
        return "pcm_s32le"
    raise ValueError(f"Unsupported WAV bit depth: {bits_per_sample}")


def filter_complex() -> str:
    split_labels = "".join(f"[in{index}]" for index in range(len(STEMS)))
    parts = [f"[0:a]asplit={len(STEMS)}{split_labels}"]
    for index, (stem_name, pan) in enumerate(STEMS):
        parts.append(f"[in{index}]pan={pan}[{stem_name}]")
    return ";".join(parts)


def concat_list_file(files: list[Path], tmp_dir: Path) -> Path:
    list_path = tmp_dir / "concat-list.txt"
    with list_path.open("w", encoding="utf-8") as handle:
        for file_path in files:
            escaped = str(file_path.resolve()).replace("\\", "/").replace("'", "'\\''")
            handle.write(f"file '{escaped}'\n")
    return list_path


def build_ffmpeg_command(
    ffmpeg: str,
    concat_list: Path,
    output_dir: Path,
    codec: str,
    overwrite: bool,
) -> list[str]:
    command = [
        ffmpeg,
        "-hide_banner",
        "-nostdin",
        "-y" if overwrite else "-n",
        "-f",
        "concat",
        "-safe",
        "0",
        "-i",
        str(concat_list),
        "-filter_complex",
        filter_complex(),
    ]

    for stem_name, _pan in STEMS:
        command.extend(["-map", f"[{stem_name}]", "-c:a", codec, str(output_dir / f"{stem_name}.wav")])

    return command


def measure_max_volume_db(ffmpeg: str, audio_path: Path) -> float | None:
    command = [
        ffmpeg,
        "-hide_banner",
        "-nostdin",
        "-i",
        str(audio_path),
        "-af",
        "volumedetect",
        "-f",
        "null",
        os.devnull,
    ]
    completed = subprocess.run(command, capture_output=True, text=True, check=True)
    output = completed.stdout + completed.stderr
    match = MAX_VOLUME_RE.search(output)
    if not match or match.group(1) == "-inf":
        return None
    return float(match.group(1))


def normalize_peak(
    ffmpeg: str,
    audio_path: Path,
    codec: str,
    target_db: float,
    log=print,
) -> None:
    max_volume = measure_max_volume_db(ffmpeg, audio_path)
    if max_volume is None:
        log(f"- {audio_path.name}: silence detecte, normalisation ignoree")
        return

    gain_db = target_db - max_volume
    temp_path = audio_path.with_name(f"{audio_path.stem}.normalizing.tmp{audio_path.suffix}")
    if temp_path.exists():
        temp_path.unlink()

    command = [
        ffmpeg,
        "-hide_banner",
        "-nostdin",
        "-y",
        "-i",
        str(audio_path),
        "-af",
        f"volume={gain_db:.6f}dB",
        "-c:a",
        codec,
        str(temp_path),
    ]
    subprocess.run(command, check=True)
    temp_path.replace(audio_path)
    log(f"- {audio_path.name}: pic {max_volume:.1f} dBFS, gain {gain_db:+.1f} dB")


def apply_gain(
    ffmpeg: str,
    audio_path: Path,
    codec: str,
    gain_db: float,
    log=print,
) -> None:
    if abs(gain_db) < 0.000001:
        return

    temp_path = audio_path.with_name(f"{audio_path.stem}.gain.tmp{audio_path.suffix}")
    if temp_path.exists():
        temp_path.unlink()

    command = [
        ffmpeg,
        "-hide_banner",
        "-nostdin",
        "-y",
        "-i",
        str(audio_path),
        "-af",
        f"volume={gain_db:.6f}dB",
        "-c:a",
        codec,
        str(temp_path),
    ]
    subprocess.run(command, check=True)
    temp_path.replace(audio_path)
    log(f"- {audio_path.name}: gain {gain_db:+.1f} dB")


def validate_wavs(wav_infos: list[WavInfo]) -> None:
    if not wav_infos:
        raise ValueError("Aucun fichier WAV trouve dans ce dossier.")

    reference = wav_infos[0]
    for wav_info in wav_infos:
        if wav_info.channels < 8:
            raise ValueError(f"{wav_info.path.name} contient {wav_info.channels} canal/canaux, pas 8.")
        if wav_info.sample_rate != reference.sample_rate:
            raise ValueError("Les WAV n'ont pas tous le meme sample rate.")
        if wav_info.bits_per_sample != reference.bits_per_sample:
            raise ValueError("Les WAV n'ont pas tous la meme resolution en bits.")


def extract_tracks(
    input_dir: Path,
    output_dir: Path | None = None,
    ffmpeg_path: str | None = None,
    overwrite: bool = False,
    normalize_peak_db: float | None = None,
    stem_gains_db: dict[str, float] | None = None,
    log=print,
) -> Path:
    input_dir = input_dir.resolve()
    if output_dir is None:
        output_dir = input_dir / DEFAULT_OUTPUT_FOLDER_NAME
    output_dir = output_dir.resolve()

    if not input_dir.is_dir():
        raise ValueError(f"Dossier source invalide: {input_dir}")

    wav_paths = collect_wav_paths(input_dir)
    wav_infos = [parse_wav_info(path) for path in wav_paths]
    validate_wavs(wav_infos)

    ffmpeg = find_ffmpeg(ffmpeg_path)
    codec = codec_for_bits(wav_infos[0].bits_per_sample)
    output_dir.mkdir(parents=True, exist_ok=True)

    log(f"Dossier source: {input_dir}")
    log(f"Dossier sortie: {output_dir}")
    log(f"Moteur: {ffmpeg}")
    log(f"Format: {wav_infos[0].channels} canaux, {wav_infos[0].sample_rate} Hz, {wav_infos[0].bits_per_sample} bits")
    if wav_infos[0].track_names:
        log("Pistes MixPre detectees: " + ", ".join(wav_infos[0].track_names))
    log("Fichiers traites:")
    for wav_info in wav_infos:
        log(f"- {wav_info.path.name}: {wav_info.duration_seconds / 60:.1f} min")

    with tempfile.TemporaryDirectory() as tmp:
        concat_list = concat_list_file(wav_paths, Path(tmp))
        command = build_ffmpeg_command(ffmpeg, concat_list, output_dir, codec, overwrite)
        log("Lancement extraction...")
        subprocess.run(command, check=True)

    log("Fichiers crees:")
    for stem_name, _pan in STEMS:
        log(f"- {output_dir / f'{stem_name}.wav'}")

    if stem_gains_db:
        log("Application des gains correctifs...")
        for stem_name, _pan in STEMS:
            apply_gain(ffmpeg, output_dir / f"{stem_name}.wav", codec, stem_gains_db.get(stem_name, 0.0), log)

    if normalize_peak_db is not None:
        log(f"Normalisation peak a {normalize_peak_db:g} dBFS...")
        for stem_name, _pan in STEMS:
            normalize_peak(ffmpeg, output_dir / f"{stem_name}.wav", codec, normalize_peak_db, log)

    return output_dir


def main() -> int:
    parser = argparse.ArgumentParser(description="Extract concatenated MixPre track stems from polyWAV files.")
    parser.add_argument("input_dir", type=Path, help="Dossier contenant les WAV MixPre.")
    parser.add_argument("-o", "--output-dir", type=Path, help="Dossier de sortie. Defaut: INPUT/piste extraite.")
    parser.add_argument("--ffmpeg", help="Chemin vers ffmpeg.exe.")
    parser.add_argument("--overwrite", action="store_true", help="Ecraser les fichiers de sortie existants.")
    parser.add_argument(
        "--default-gains",
        "--gains",
        "--gain",
        dest="default_gains",
        action="store_true",
        help="Appliquer le gain par defaut: VOIX -10 dB, GUEST1 +5 dB, GUEST2 +5 dB.",
    )
    parser.add_argument(
        "--normalize-peak-db",
        type=float,
        help="Normaliser chaque fichier extrait pour que son pic atteigne cette valeur, par exemple -3.",
    )
    args = parser.parse_args()

    stem_gains = DEFAULT_STEM_GAINS_DB if args.default_gains else None
    extract_tracks(
        args.input_dir,
        args.output_dir,
        args.ffmpeg,
        args.overwrite,
        args.normalize_peak_db,
        stem_gains,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
