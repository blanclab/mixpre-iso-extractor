#!/usr/bin/env python3
"""Small GUI for MixPre ISO Extractor."""

from __future__ import annotations

import queue
import shutil
import subprocess
import threading
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

import mixpre_iso_extractor as extractor


class MixPreTracksGui(tk.Tk):
    def __init__(self) -> None:
        super().__init__()
        self.title("MixPre ISO Extractor")
        self.geometry("760x520")
        self.minsize(720, 500)

        self.worker_queue: queue.Queue[tuple[str, str]] = queue.Queue()

        self.input_folder = tk.StringVar()
        self.output_folder = tk.StringVar(value="Choisis un dossier source")
        self.ffmpeg_path = tk.StringVar()
        self.overwrite = tk.BooleanVar(value=False)
        self.normalize_peak = tk.BooleanVar(value=False)
        self.normalize_target = tk.StringVar(value="-3")
        self.use_gains = tk.BooleanVar(value=True)
        self.stem_gain_vars = {
            stem_name: tk.StringVar(value=f"{extractor.DEFAULT_STEM_GAINS_DB.get(stem_name, 0.0):g}")
            for stem_name, _pan in extractor.STEMS
        }

        self._build_ui()
        self._detect_ffmpeg()
        self.after(100, self._poll_worker_queue)

    def _build_ui(self) -> None:
        container = ttk.Frame(self, padding=16)
        container.pack(fill=tk.BOTH, expand=True)
        container.columnconfigure(1, weight=1)
        container.rowconfigure(8, weight=1)

        title = ttk.Label(container, text="MixPre ISO Extractor")
        title.grid(row=0, column=0, columnspan=3, sticky="w", pady=(0, 14))

        ttk.Label(container, text="Dossier WAV").grid(row=1, column=0, sticky="w", padx=(0, 10), pady=6)
        ttk.Entry(container, textvariable=self.input_folder).grid(row=1, column=1, sticky="ew", pady=6)
        ttk.Button(container, text="Parcourir...", command=self._browse_input).grid(row=1, column=2, padx=(10, 0), pady=6)

        ttk.Label(container, text="Dossier sortie").grid(row=2, column=0, sticky="w", padx=(0, 10), pady=6)
        ttk.Entry(container, textvariable=self.output_folder, state="readonly").grid(row=2, column=1, sticky="ew", pady=6)
        ttk.Label(container, text="auto").grid(row=2, column=2, sticky="w", padx=(10, 0), pady=6)

        ttk.Label(container, text="ffmpeg").grid(row=3, column=0, sticky="w", padx=(0, 10), pady=6)
        ttk.Entry(container, textvariable=self.ffmpeg_path).grid(row=3, column=1, sticky="ew", pady=6)
        ttk.Button(container, text="Parcourir...", command=self._browse_ffmpeg).grid(row=3, column=2, padx=(10, 0), pady=6)

        options = ttk.LabelFrame(container, text="Options")
        options.grid(row=4, column=0, columnspan=3, sticky="ew", pady=(12, 8))
        options.columnconfigure(0, weight=1)
        options.columnconfigure(1, weight=1)
        options.columnconfigure(2, weight=1)
        options.columnconfigure(3, weight=1)

        ttk.Checkbutton(options, text="Ecraser les fichiers existants", variable=self.overwrite).grid(
            row=0, column=0, sticky="w", padx=10, pady=8
        )
        ttk.Checkbutton(options, text="Normaliser peak", variable=self.normalize_peak).grid(
            row=0, column=1, sticky="w", padx=10, pady=8
        )
        ttk.Entry(options, textvariable=self.normalize_target, width=7).grid(row=0, column=2, sticky="w", padx=10, pady=8)
        ttk.Label(options, text="dBFS").grid(row=0, column=2, sticky="w", padx=(68, 10), pady=8)
        ttk.Checkbutton(options, text="Gain", variable=self.use_gains).grid(
            row=0, column=3, sticky="w", padx=10, pady=8
        )

        ttk.Label(options, text="Gains dB").grid(row=1, column=0, sticky="w", padx=10, pady=(8, 2))
        for index, (stem_name, _pan) in enumerate(extractor.STEMS):
            row_offset = 2 + (index // 3) * 2
            column = index % 3
            ttk.Label(options, text=stem_name).grid(row=row_offset, column=column, sticky="w", padx=10, pady=2)
            ttk.Entry(options, textvariable=self.stem_gain_vars[stem_name], width=7).grid(
                row=row_offset + 1, column=column, sticky="w", padx=10, pady=(0, 8)
            )
        ttk.Label(options, text="Sorties: MixLR, VOIX, NTG, HOOT_LR, GUEST1, GUEST2").grid(
            row=6, column=0, columnspan=4, sticky="w", padx=10, pady=8
        )

        self.run_button = ttk.Button(container, text="Run extraction", command=self._start_extraction)
        self.run_button.grid(row=5, column=0, columnspan=2, sticky="ew", pady=(12, 8))

        self.install_button = ttk.Button(container, text="Installer ffmpeg", command=self._start_ffmpeg_install)
        self.install_button.grid(row=5, column=2, sticky="ew", padx=(10, 0), pady=(12, 8))

        self.progress = ttk.Progressbar(container, mode="indeterminate")
        self.progress.grid(row=6, column=0, columnspan=3, sticky="ew", pady=(0, 10))

        ttk.Label(container, text="Journal").grid(row=7, column=0, columnspan=3, sticky="w")
        self.log = tk.Text(container, height=12, wrap="word")
        self.log.grid(row=8, column=0, columnspan=3, sticky="nsew")
        scrollbar = ttk.Scrollbar(container, orient=tk.VERTICAL, command=self.log.yview)
        scrollbar.grid(row=8, column=3, sticky="ns")
        self.log.configure(yscrollcommand=scrollbar.set)
        self._log("Pret. Choisis le dossier contenant les WAV MixPre, puis clique Run extraction.")

    def _detect_ffmpeg(self) -> None:
        try:
            ffmpeg = extractor.find_ffmpeg()
        except FileNotFoundError:
            self._log("ffmpeg introuvable. Clique Installer ffmpeg ou indique ffmpeg.exe manuellement.")
            return
        self.ffmpeg_path.set(ffmpeg)
        self._log(f"ffmpeg detecte: {ffmpeg}")

    def _browse_input(self) -> None:
        folder = filedialog.askdirectory(title="Choisir le dossier contenant les WAV MixPre")
        if folder:
            self.input_folder.set(folder)
            self.output_folder.set(str(Path(folder) / extractor.DEFAULT_OUTPUT_FOLDER_NAME))

    def _browse_ffmpeg(self) -> None:
        file_path = filedialog.askopenfilename(
            title="Choisir ffmpeg.exe",
            filetypes=(("ffmpeg.exe", "ffmpeg.exe"), ("Executables", "*.exe"), ("Tous les fichiers", "*.*")),
        )
        if file_path:
            self.ffmpeg_path.set(file_path)

    def _log(self, text: str) -> None:
        self.log.insert(tk.END, text + "\n")
        self.log.see(tk.END)

    def _set_busy(self, busy: bool) -> None:
        state = tk.DISABLED if busy else tk.NORMAL
        self.run_button.configure(state=state)
        self.install_button.configure(state=state)
        if busy:
            self.progress.start(10)
        else:
            self.progress.stop()

    def _validate(self) -> tuple[Path, Path, str | None, float | None, dict[str, float] | None] | None:
        input_folder = Path(self.input_folder.get()).expanduser()
        if not input_folder.is_dir():
            messagebox.showerror("Dossier WAV invalide", "Choisis un dossier WAV existant.")
            return None

        output_folder = input_folder / extractor.DEFAULT_OUTPUT_FOLDER_NAME
        self.output_folder.set(str(output_folder))

        ffmpeg = self.ffmpeg_path.get().strip() or None
        if ffmpeg and not Path(ffmpeg).is_file():
            messagebox.showerror("ffmpeg invalide", "Le chemin ffmpeg indique n'existe pas.")
            return None

        normalize_target = None
        if self.normalize_peak.get():
            try:
                normalize_target = float(self.normalize_target.get().replace(",", "."))
            except ValueError:
                messagebox.showerror("Normalisation invalide", "Indique une valeur en dBFS, par exemple -3.")
                return None
            if normalize_target > 0:
                messagebox.showerror("Normalisation invalide", "La valeur cible doit etre negative ou egale a 0 dBFS.")
                return None

        stem_gains = None
        if self.use_gains.get():
            stem_gains = {}
            for stem_name, value_var in self.stem_gain_vars.items():
                try:
                    stem_gains[stem_name] = float(value_var.get().replace(",", "."))
                except ValueError:
                    messagebox.showerror("Gain invalide", f"Le gain de {stem_name} doit etre un nombre en dB.")
                    return None

        return input_folder, output_folder, ffmpeg, normalize_target, stem_gains

    def _start_extraction(self) -> None:
        validated = self._validate()
        if validated is None:
            return

        input_folder, output_folder, ffmpeg, normalize_target, stem_gains = validated
        self._set_busy(True)
        self._log("")
        self._log(f"Analyse: {input_folder}")

        thread = threading.Thread(
            target=self._extract_worker,
            args=(input_folder, output_folder, ffmpeg, normalize_target, stem_gains),
            daemon=True,
        )
        thread.start()

    def _extract_worker(
        self,
        input_folder: Path,
        output_folder: Path,
        ffmpeg: str | None,
        normalize_target: float | None,
        stem_gains: dict[str, float] | None,
    ) -> None:
        try:
            extractor.extract_tracks(
                input_dir=input_folder,
                output_dir=output_folder,
                ffmpeg_path=ffmpeg,
                overwrite=self.overwrite.get(),
                normalize_peak_db=normalize_target,
                stem_gains_db=stem_gains,
                log=self._thread_log,
            )
            self.worker_queue.put(("ok", f"Extraction terminee: {output_folder}"))
        except FileNotFoundError as exc:
            self.worker_queue.put(("error", str(exc)))
        except subprocess.CalledProcessError as exc:
            self.worker_queue.put(("error", f"ffmpeg a retourne une erreur: code {exc.returncode}"))
        except Exception as exc:  # noqa: BLE001 - GUI should surface all extraction errors.
            self.worker_queue.put(("error", str(exc)))

    def _thread_log(self, text: str) -> None:
        self.worker_queue.put(("log", text))

    def _start_ffmpeg_install(self) -> None:
        if shutil.which("winget") is None:
            messagebox.showerror("winget introuvable", "winget est introuvable. Installe ffmpeg manuellement.")
            return

        if not messagebox.askyesno(
            "Installer ffmpeg",
            "Installer ffmpeg avec winget ? Une fenetre PowerShell peut demander confirmation.",
        ):
            return

        self._set_busy(True)
        self._log("")
        self._log("Installation de ffmpeg avec winget...")
        thread = threading.Thread(target=self._install_worker, daemon=True)
        thread.start()

    def _install_worker(self) -> None:
        command = [
            "winget",
            "install",
            "--id",
            "Gyan.FFmpeg",
            "-e",
            "--accept-source-agreements",
            "--accept-package-agreements",
        ]
        try:
            subprocess.run(command, check=True)
            self.worker_queue.put(("install-ok", "ffmpeg installe. Relance l'interface si le chemin n'est pas detecte."))
        except subprocess.CalledProcessError as exc:
            self.worker_queue.put(("error", f"Installation ffmpeg echouee: code {exc.returncode}"))

    def _poll_worker_queue(self) -> None:
        try:
            status, text = self.worker_queue.get_nowait()
        except queue.Empty:
            self.after(100, self._poll_worker_queue)
            return

        if status == "log":
            self._log(text)
        elif status == "install-ok":
            self._set_busy(False)
            self._log(text)
            self._detect_ffmpeg()
            messagebox.showinfo("Termine", text)
        else:
            self._set_busy(False)
            self._log(text)
            if status == "ok":
                messagebox.showinfo("Termine", "Pistes extraites avec succes.")
            else:
                messagebox.showerror("Erreur", text)
        self.after(100, self._poll_worker_queue)


def main() -> None:
    app = MixPreTracksGui()
    app.mainloop()


if __name__ == "__main__":
    main()
