#!/usr/bin/env python3
"""MidMod LittleFS Manager - build and flash a custom LittleFS image to M5StickC PLUS2.

Features:
  - Add/remove .mid and .csv files (optionally into subfolders)
  - Build a LittleFS image with the same layout the firmware expects
  - Detect serial ports, flash the image to the LittleFS partition (0x410000)
  - Read back / verify the partition

Build:  pyinstaller --noconfirm --onefile --windowed lfs_tool.py
Run:    python lfs_tool.py   (or the packaged .exe)
"""

import os
import sys
import shutil
import subprocess
import tempfile
import threading
import queue
from pathlib import Path

import tkinter as tk
from tkinter import ttk, filedialog, messagebox

# ---------------------------------------------------------------------------
# Configuration
# ---------------------------------------------------------------------------
PARTITION_OFFSET = 0x410000
FS_SIZE = 0x3F0000           # 4128768 bytes = 3.9375 MiB
FS_PAGE = 256
FS_BLOCK = 4096

if getattr(sys, "frozen", False):
    # PyInstaller: sys._MEIPASS holds bundled binaries; the .exe itself sits
    # in <project>/tools/dist, so the project root is two levels up.
    BUNDLE_DIR = Path(getattr(sys, "_MEIPASS", Path(sys.executable).parent))
    EXE_DIR = Path(sys.executable).resolve().parent
    APP_DIR = EXE_DIR
    PROJECT_DIR = EXE_DIR.parent.parent
else:
    BUNDLE_DIR = Path(__file__).resolve().parent
    APP_DIR = BUNDLE_DIR
    PROJECT_DIR = APP_DIR.parent
PIO_PACKAGES = Path.home() / ".platformio" / "packages"


def find_mklittlefs():
    candidates = [
        BUNDLE_DIR / "mklittlefs.exe",
        PIO_PACKAGES / "tool-mklittlefs" / "mklittlefs.exe",
        APP_DIR / "mklittlefs.exe",
    ]
    for p in candidates:
        if p.exists():
            return str(p)
    found = shutil.which("mklittlefs")
    return found


def find_esptool():
    candidates = [
        PIO_PACKAGES / "tool-esptoolpy" / "esptool.py",
        PIO_PACKAGES / "tool-esptoolpy@2.40900.250804" / "esptool.py",
    ]
    for p in candidates:
        if p.exists():
            return str(p)
    return None


def python_exe():
    """Python interpreter to run esptool.py with."""
    if getattr(sys, "frozen", False):
        # Packaged: prefer the system python that has esptool installed.
        for name in ("py -3", "python", "python3"):
            try:
                subprocess.run(name.split() + ["-c", "import esptool"],
                               capture_output=True, check=True, timeout=5)
                return name.split()
            except Exception:
                continue
        return ["python"]
    return [sys.executable]


def list_ports():
    """List candidate serial ports using pyserial if available."""
    ports = []
    try:
        import serial.tools.list_ports as lp
        for p in lp.comports():
            ports.append((p.device, p.description))
    except Exception:
        pass
    if not ports:
        # Windows fallback via WMI-free registry query
        try:
            import winreg
            key = winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE,
                                 r"HARDWARE\DEVICEMAP\SERIALCOMM")
            i = 0
            while True:
                try:
                    _, val, _ = winreg.EnumValue(key, i)
                    ports.append((val, ""))
                    i += 1
                except OSError:
                    break
        except Exception:
            pass
    return ports


# ---------------------------------------------------------------------------
# Worker thread: long-running commands
# ---------------------------------------------------------------------------
class Worker(threading.Thread):
    def __init__(self, fn, done_callback, log_queue):
        super().__init__(daemon=True)
        self.fn = fn
        self.done = done_callback
        self.q = log_queue
        self.result = None
        self.error = None

    def run(self):
        try:
            self.result = self.fn(self.log)
        except Exception as e:
            self.error = e
            self.q.put(("ERR", str(e)))
        finally:
            self.q.put(("DONE", None))

    def log(self, text):
        self.q.put(("LOG", str(text)))


# ---------------------------------------------------------------------------
# GUI
# ---------------------------------------------------------------------------
class App(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("MidMod LittleFS Manager  -  M5StickC PLUS2")
        self.geometry("820x620")
        self.minsize(760, 560)
        self.files = []                 # list of (source_path, arcname)
        self.q = queue.Queue()
        self.worker = None
        self.busy = False
        self._build_ui()
        self.after(120, self._poll_queue)
        self._refresh_ports()

    # ---- UI construction ---------------------------------------------------
    def _build_ui(self):
        style = ttk.Style(self)
        try:
            style.theme_use("clam")
        except Exception:
            pass

        top = ttk.Frame(self, padding=(12, 10, 12, 6))
        top.pack(fill="x")
        ttk.Label(top, text="MidMod LittleFS Manager",
                  font=("Segoe UI", 15, "bold")).pack(anchor="w")
        ttk.Label(top, text="Package .mid / .csv files and flash them to the 4 MB LittleFS "
                            "partition at 0x410000.",
                  foreground="#555").pack(anchor="w", pady=(2, 0))

        # --- file list ---
        lf = ttk.LabelFrame(self, text=" Files to install ", padding=(8, 6))
        lf.pack(fill="both", expand=True, padx=12, pady=(8, 6))
        cols = ("name", "size", "src")
        self.tree = ttk.Treeview(lf, columns=cols, show="headings", height=10)
        self.tree.heading("name", text="Name in LittleFS")
        self.tree.heading("size", text="Size")
        self.tree.heading("src", text="Source")
        self.tree.column("name", width=230, anchor="w")
        self.tree.column("size", width=90, anchor="e")
        self.tree.column("src", width=420, anchor="w")
        sb = ttk.Scrollbar(lf, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=sb.set)
        self.tree.pack(side="left", fill="both", expand=True)
        sb.pack(side="right", fill="y")

        btns = ttk.Frame(lf)
        btns.pack(fill="x", pady=(6, 0))
        ttk.Button(btns, text="Add MIDI...", command=self.add_midi).pack(side="left")
        ttk.Button(btns, text="Add CSV...", command=self.add_csv).pack(side="left", padx=6)
        ttk.Button(btns, text="Add folder...", command=self.add_folder).pack(side="left")
        ttk.Button(btns, text="Remove", command=self.remove_selected).pack(side="left", padx=6)
        ttk.Button(btns, text="Clear", command=self.clear_files).pack(side="left")
        ttk.Button(btns, text="Reset to defaults", command=self.load_defaults).pack(side="right")

        # --- usage bar ---
        uf = ttk.Frame(self, padding=(12, 2))
        uf.pack(fill="x")
        self.usage_var = tk.StringVar(value="0 B / 4,128,768 B  (0%)")
        ttk.Label(uf, text="Image usage:").pack(side="left")
        ttk.Label(uf, textvariable=self.usage_var).pack(side="left", padx=6)
        self.pb = ttk.Progressbar(uf, mode="determinate", maximum=100, length=220)
        self.pb.pack(side="right")

        # --- serial / options ---
        cf = ttk.LabelFrame(self, text=" Device ", padding=(8, 6))
        cf.pack(fill="x", padx=12, pady=6)
        row1 = ttk.Frame(cf)
        row1.pack(fill="x", pady=(0, 4))
        ttk.Label(row1, text="Serial port:").pack(side="left")
        self.port_var = tk.StringVar()
        self.port_combo = ttk.Combobox(row1, textvariable=self.port_var, width=46)
        self.port_combo.pack(side="left", padx=4)
        ttk.Button(row1, text="Refresh", command=self._refresh_ports, width=9).pack(side="left", padx=4)

        row2 = ttk.Frame(cf)
        row2.pack(fill="x")
        ttk.Label(row2, text="Baud:").pack(side="left")
        self.baud_var = tk.StringVar(value="1500000")
        ttk.Combobox(row2, textvariable=self.baud_var, width=10,
                     values=["1500000", "921600", "460800", "115200"]).pack(side="left", padx=(4, 0))
        self.backup_var = tk.BooleanVar(value=True)
        ttk.Checkbutton(row2, text="Backup existing LittleFS before flashing",
                        variable=self.backup_var).pack(side="left", padx=(16, 0))

        # --- actions ---
        af = ttk.Frame(self, padding=(12, 2))
        af.pack(fill="x")
        ttk.Button(af, text="Build image...", command=self.build_image).pack(side="left")
        ttk.Button(af, text="Build + Flash", command=self.build_and_flash).pack(side="left", padx=8)
        ttk.Button(af, text="Flash existing image...", command=self.flash_existing).pack(side="left")
        ttk.Button(af, text="Read back...", command=self.read_back).pack(side="left", padx=8)

        # --- log ---
        lff = ttk.LabelFrame(self, text=" Log ", padding=(6, 4))
        lff.pack(fill="both", expand=True, padx=12, pady=(6, 10))
        self.logtext = tk.Text(lff, height=9, wrap="none", font=("Consolas", 10))
        self.logtext.pack(fill="both", expand=True)

        self.status = tk.StringVar(value="Ready")
        ttk.Label(self, textvariable=self.status, relief="sunken",
                  anchor="w", padding=(6, 2)).pack(fill="x", side="bottom")

    # ---- helpers -----------------------------------------------------------
    def _log(self, text):
        self.logtext.insert("end", text + "\n")
        self.logtext.see("end")
        self.update_idletasks()

    def _poll_queue(self):
        try:
            while True:
                kind, val = self.q.get_nowait()
                if kind == "LOG":
                    self._log(val)
                elif kind == "ERR":
                    self._log("ERROR: " + val)
                elif kind == "DONE":
                    self.busy = False
                    self.status.set("Ready")
                    if self.worker and self.worker.error is None and self.worker.result:
                        self._log("Finished: " + str(self.worker.result))
        except queue.Empty:
            pass
        self.after(120, self._poll_queue)

    def _set_busy(self, msg):
        if self.busy:
            messagebox.showinfo("Busy", "Another operation is running.")
            return False
        self.busy = True
        self.status.set(msg)
        self.logtext.delete("1.0", "end")
        return True

    def _refresh_ports(self):
        ports = list_ports()
        vals = ["%s  - %s" % (d, desc) for d, desc in ports]
        self.port_combo["values"] = vals
        if vals and not self.port_var.get():
            self.port_var.set(vals[0])
        if not vals:
            self.port_var.set("")

    def _port(self):
        val = self.port_var.get().strip()
        return val.split()[0] if val else ""

    def _total_size(self):
        return sum(os.path.getsize(src) for src, _ in self.files if os.path.isfile(src))

    def _update_usage(self):
        total = self._total_size()
        pct = min(100, total * 100 // FS_SIZE)
        self.usage_var.set("%s / %s B  (%d%%)" % (
            format(total, ","), format(FS_SIZE, ","), pct))
        self.pb["value"] = pct

    def _add_paths(self, paths, arcprefix=""):
        for p in paths:
            p = Path(p)
            if p.is_dir():
                for f in p.rglob("*"):
                    if f.is_file():
                        rel = f.relative_to(p.parent if arcprefix else p)
                        arc = str(Path(arcprefix) / rel).replace("\\", "/").lstrip("/")
                        self.files.append((str(f), arc))
            else:
                arc = str(Path(arcprefix) / p.name).replace("\\", "/").lstrip("/")
                self.files.append((str(p), arc))
        self._refresh_tree()

    def _refresh_tree(self):
        for row in self.tree.get_children():
            self.tree.delete(row)
        for src, arc in self.files:
            try:
                sz = format(os.path.getsize(src), ",") + " B"
            except OSError:
                sz = "?"
            self.tree.insert("", "end", values=(arc, sz, src))
        self._update_usage()

    # ---- file actions ------------------------------------------------------
    def add_midi(self):
        paths = filedialog.askopenfilenames(
            title="Select MIDI files", filetypes=[("MIDI files", "*.mid *.midi"), ("All files", "*.*")])
        if paths:
            self._add_paths(paths)
            self._log("Added %d MIDI file(s)" % len(paths))

    def add_csv(self):
        paths = filedialog.askopenfilenames(
            title="Select CSV profiles", filetypes=[("CSV profiles", "*.csv"), ("All files", "*.*")])
        if paths:
            self._add_paths(paths)
            self._log("Added %d CSV file(s)" % len(paths))

    def add_folder(self):
        d = filedialog.askdirectory(title="Select folder to add (keeps subfolders)")
        if d:
            before = len(self.files)
            self._add_paths(Path(d).glob("*.*"), arcprefix=Path(d).name)
            self._log("Added %d file(s) from folder" % (len(self.files) - before))

    def remove_selected(self):
        for item in self.tree.selection():
            idx = self.tree.index(item)
            if 0 <= idx < len(self.files):
                del self.files[idx]
        self._refresh_tree()

    def clear_files(self):
        self.files.clear()
        self._refresh_tree()

    def load_defaults(self):
        data_dir = PROJECT_DIR / "data"
        if not data_dir.exists():
            messagebox.showwarning("Not found", "Default data folder not found: %s" % data_dir)
            return
        self.files.clear()
        self._add_paths(list(data_dir.glob("*")))
        self._log("Loaded default files from %s" % data_dir)

    # ---- operations --------------------------------------------------------
    def _build_image(self, out_path, log):
        mkfs = find_mklittlefs()
        if not mkfs:
            raise RuntimeError("mklittlefs.exe not found. Install PlatformIO or place it next to this tool.")
        total = self._total_size()
        if total > FS_SIZE:
            raise RuntimeError("Files too large: %s B > %s B" % (format(total, ","), format(FS_SIZE, ",")))

        with tempfile.TemporaryDirectory(prefix="midmod_lfs_") as tmp:
            stage = Path(tmp)
            for src, arc in self.files:
                dst = stage / arc
                dst.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(src, dst)
                log("  + %s (%s B)" % (arc, format(os.path.getsize(src), ",")))
            cmd = [mkfs, "-c", str(stage), "-p", str(FS_PAGE),
                   "-b", str(FS_BLOCK), "-s", str(FS_SIZE), str(out_path)]
            log("Running: " + " ".join(cmd))
            proc = subprocess.run(cmd, capture_output=True, text=True)
            if proc.stdout:
                log(proc.stdout.strip())
            if proc.returncode != 0:
                raise RuntimeError("mklittlefs failed: %s" % proc.stderr.strip())
        return str(out_path)

    def _run_esptool(self, args, log):
        esp = find_esptool()
        if not esp:
            raise RuntimeError("esptool.py not found. Install PlatformIO.")
        cmd = python_exe() + [esp] + args
        log("Running: " + " ".join(cmd))
        proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                text=True, bufsize=1)
        assert proc.stdout is not None
        for line in proc.stdout:
            line = line.rstrip()
            if line:
                log(line)
        rc = proc.wait()
        if rc != 0:
            raise RuntimeError("esptool failed with exit code %d" % rc)

    def build_image(self):
        if not self.files:
            messagebox.showwarning("No files", "Add some files first.")
            return
        out = filedialog.asksaveasfilename(title="Save LittleFS image",
                                           defaultextension=".bin",
                                           initialfile="littlefs_custom.bin",
                                           filetypes=[("Binary image", "*.bin")])
        if not out:
            return
        if not self._set_busy("Building image..."):
            return
        self.worker = Worker(lambda log: self._build_image(out, log),
                             None, self.q)
        self.worker.start()

    def build_and_flash(self):
        if not self.files:
            messagebox.showwarning("No files", "Add some files first.")
            return
        port = self._port()
        if not port:
            messagebox.showwarning("No port", "Select a serial port first.")
            return
        if self._total_size() > FS_SIZE:
            messagebox.showerror("Too large", "Selected files exceed the LittleFS partition size.")
            return

        def job(log):
            img = PROJECT_DIR / "release" / "littlefs_custom.bin"
            img.parent.mkdir(parents=True, exist_ok=True)
            self._build_image(img, log)
            if self.backup_var.get():
                bak = img.with_suffix(".backup.bin")
                log("Backing up current LittleFS partition to %s" % bak.name)
                self._run_esptool([
                    "--port", port, "--baud", self.baud_var.get(),
                    "read_flash", hex(PARTITION_OFFSET), hex(FS_SIZE), str(bak)], log)
            log("Flashing LittleFS image at %s..." % hex(PARTITION_OFFSET))
            self._run_esptool([
                "--port", port, "--baud", self.baud_var.get(),
                "write_flash", hex(PARTITION_OFFSET), str(img)], log)
            return "Flashed %s to %s" % (img.name, port)

        if self._set_busy("Building and flashing..."):
            self.worker = Worker(job, None, self.q)
            self.worker.start()

    def flash_existing(self):
        img = filedialog.askopenfilename(title="Select LittleFS image",
                                         filetypes=[("Binary image", "*.bin")])
        if not img:
            return
        port = self._port()
        if not port:
            messagebox.showwarning("No port", "Select a serial port first.")
            return

        def job(log):
            if self.backup_var.get():
                bak = Path(img).with_suffix(".backup.bin")
                self._run_esptool(["--port", port, "--baud", self.baud_var.get(),
                                   "read_flash", hex(PARTITION_OFFSET), hex(FS_SIZE), str(bak)], log)
            self._run_esptool(["--port", port, "--baud", self.baud_var.get(),
                               "write_flash", hex(PARTITION_OFFSET), img], log)
            return "Flashed %s to %s" % (Path(img).name, port)

        if self._set_busy("Flashing..."):
            self.worker = Worker(job, None, self.q)
            self.worker.start()

    def read_back(self):
        port = self._port()
        if not port:
            messagebox.showwarning("No port", "Select a serial port first.")
            return
        out = filedialog.asksaveasfilename(title="Save LittleFS dump",
                                           defaultextension=".bin",
                                           initialfile="littlefs_dump.bin",
                                           filetypes=[("Binary image", "*.bin")])
        if not out:
            return

        def job(log):
            self._run_esptool(["--port", port, "--baud", self.baud_var.get(),
                               "read_flash", hex(PARTITION_OFFSET), hex(FS_SIZE), out], log)
            return "Saved dump to %s" % out

        if self._set_busy("Reading partition..."):
            self.worker = Worker(job, None, self.q)
            self.worker.start()


def main():
    app = App()
    app.mainloop()


if __name__ == "__main__":
    main()
