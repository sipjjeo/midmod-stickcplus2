#!/usr/bin/env python3
"""MidMod Flash Station v2.0 - firmware + LittleFS flashing for M5StickC PLUS2.

What's new in v2.0:
  - Bundled firmware image (bootloader / partitions / app) inside the exe
  - Embedded tone-mapping CSV profiles (sc55mk2.csv, sc88pro.csv) added to
    every generated LittleFS image automatically
  - One-click full flash: firmware + custom files in one pass
  - Drop-in firmware updates: put a `firmware/` folder next to the .exe to
    override the bundled one, no tool rebuild needed
  - Version/manifest display and firmware-package validation
  - All v1.x LittleFS file-management features retained

Build:
  pyinstaller --noconfirm --onefile --windowed --name "MidMod-Flash-Station" \
    --add-binary "<pio>/tool-mklittlefs/mklittlefs.exe;." \
    --add-data "firmware;firmware" flash_tool.py
"""

import os
import sys
import json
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
TOOL_VERSION = "2.0"
PARTITION_OFFSET = 0x410000
FS_SIZE = 0x3F0000           # 4128768 bytes = 3.9375 MiB
FS_PAGE = 256
FS_BLOCK = 4096

BOOTLOADER_OFFSET = 0x1000
PARTITIONS_OFFSET = 0x8000
APP_OFFSET = 0x10000

if getattr(sys, "frozen", False):
    BUNDLE_DIR = Path(getattr(sys, "_MEIPASS", Path(sys.executable).parent))
    EXE_DIR = Path(sys.executable).resolve().parent
    PROJECT_DIR = EXE_DIR.parent.parent
else:
    BUNDLE_DIR = Path(__file__).resolve().parent
    EXE_DIR = BUNDLE_DIR
    PROJECT_DIR = BUNDLE_DIR.parent
PIO_PACKAGES = Path.home() / ".platformio" / "packages"
BUNDLED_FW_DIR = BUNDLE_DIR / "firmware"


def firmware_dir():
    """External firmware/ folder beside the exe takes priority over bundled."""
    external = EXE_DIR / "firmware"
    if (external / "manifest.json").exists():
        return external, "external"
    if (BUNDLED_FW_DIR / "manifest.json").exists():
        return BUNDLED_FW_DIR, "bundled"
    return None, "none"


def load_manifest(fw_dir):
    path = Path(fw_dir) / "manifest.json"
    try:
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return {}


def find_mklittlefs():
    candidates = [
        BUNDLE_DIR / "mklittlefs.exe",
        PIO_PACKAGES / "tool-mklittlefs" / "mklittlefs.exe",
        EXE_DIR / "mklittlefs.exe",
    ]
    for p in candidates:
        if p.exists():
            return str(p)
    return shutil.which("mklittlefs")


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
    if getattr(sys, "frozen", False):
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
    ports = []
    try:
        import serial.tools.list_ports as lp
        for p in lp.comports():
            ports.append((p.device, p.description))
    except Exception:
        pass
    if not ports:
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


class Worker(threading.Thread):
    def __init__(self, fn, log_queue):
        super().__init__(daemon=True)
        self.fn = fn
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


class App(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("MidMod Flash Station v%s - M5StickC PLUS2" % TOOL_VERSION)
        self.geometry("880x720")
        self.minsize(820, 640)
        self.files = []                 # (source_path, arcname)
        self.q = queue.Queue()
        self.worker = None
        self.busy = False
        self.fw_dir, self.fw_source = firmware_dir()
        self.manifest = load_manifest(self.fw_dir) if self.fw_dir else {}
        self._build_ui()
        self.after(120, self._poll_queue)
        self._refresh_ports()
        self._refresh_tree()

    # ---- UI ----------------------------------------------------------------
    def _build_ui(self):
        style = ttk.Style(self)
        try:
            style.theme_use("clam")
        except Exception:
            pass

        top = ttk.Frame(self, padding=(12, 8, 12, 4))
        top.pack(fill="x")
        ttk.Label(top, text="MidMod Flash Station  v%s" % TOOL_VERSION,
                  font=("Segoe UI", 15, "bold")).pack(anchor="w")
        ttk.Label(top, text="Flash firmware and custom MIDI / tone-mapping files to M5StickC PLUS2.",
                  foreground="#555").pack(anchor="w", pady=(2, 0))

        # --- firmware package ---
        ff = ttk.LabelFrame(self, text=" Firmware package ", padding=(8, 6))
        ff.pack(fill="x", padx=12, pady=6)
        row = ttk.Frame(ff)
        row.pack(fill="x")
        self.fw_var = tk.StringVar(value=self._fw_summary())
        ttk.Label(row, textvariable=self.fw_var, font=("Consolas", 11)).pack(side="left", fill="x", expand=True)
        ttk.Button(row, text="Open folder", command=self.open_fw_folder, width=12).pack(side="right", padx=4)
        ttk.Button(row, text="Reload", command=self.reload_firmware, width=9).pack(side="right")

        # --- files ---
        lf = ttk.LabelFrame(self, text=" Files to install into LittleFS ", padding=(8, 6))
        lf.pack(fill="both", expand=True, padx=12, pady=6)
        cols = ("name", "size", "src")
        tree_frame = ttk.Frame(lf)
        tree_frame.pack(fill="both", expand=True)
        self.tree = ttk.Treeview(tree_frame, columns=cols, show="headings", height=9)
        self.tree.heading("name", text="Name in LittleFS")
        self.tree.heading("size", text="Size")
        self.tree.heading("src", text="Source / origin")
        self.tree.column("name", width=200, anchor="w")
        self.tree.column("size", width=80, anchor="e")
        self.tree.column("src", width=300, anchor="w")
        sb = ttk.Scrollbar(tree_frame, orient="vertical", command=self.tree.yview)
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
        self.embed_var = tk.BooleanVar(value=True)
        ttk.Checkbutton(btns, text="Auto-embed 2 tone CSVs", variable=self.embed_var,
                        command=self._refresh_tree).pack(side="right")

        uf = ttk.Frame(self, padding=(12, 2))
        uf.pack(fill="x")
        self.usage_var = tk.StringVar()
        ttk.Label(uf, text="Image usage:").pack(side="left")
        ttk.Label(uf, textvariable=self.usage_var).pack(side="left", padx=6)
        self.pb = ttk.Progressbar(uf, mode="determinate", maximum=100, length=200)
        self.pb.pack(side="right")

        # --- device ---
        cf = ttk.LabelFrame(self, text=" Device ", padding=(8, 6))
        cf.pack(fill="x", padx=12, pady=6)
        row1 = ttk.Frame(cf)
        row1.pack(fill="x", pady=(0, 4))
        ttk.Label(row1, text="Serial:").pack(side="left")
        self.port_var = tk.StringVar()
        self.port_combo = ttk.Combobox(row1, textvariable=self.port_var, width=48)
        self.port_combo.pack(side="left", padx=4)
        ttk.Button(row1, text="Refresh", command=self._refresh_ports, width=9).pack(side="left", padx=4)
        row2 = ttk.Frame(cf)
        row2.pack(fill="x")
        ttk.Label(row2, text="Baud:").pack(side="left")
        self.baud_var = tk.StringVar(value="1500000")
        ttk.Combobox(row2, textvariable=self.baud_var, width=10,
                     values=["1500000", "921600", "460800", "115200"]).pack(side="left", padx=4)
        self.backup_var = tk.BooleanVar(value=True)
        ttk.Checkbutton(row2, text="Backup before flashing", variable=self.backup_var).pack(side="left", padx=(16, 0))

        # --- actions ---
        af = ttk.LabelFrame(self, text=" Actions ", padding=(8, 6))
        af.pack(fill="x", padx=12, pady=6)
        r1 = ttk.Frame(af)
        r1.pack(fill="x", pady=(0, 4))
        ttk.Button(r1, text="1. Build image...", command=self.build_image, width=20).pack(side="left")
        ttk.Button(r1, text="2. Flash files only", command=self.flash_files, width=20).pack(side="left", padx=6)
        ttk.Button(r1, text="Flash firmware only", command=self.flash_firmware, width=22).pack(side="left", padx=6)
        r2 = ttk.Frame(af)
        r2.pack(fill="x", pady=(0, 4))
        ttk.Button(r2, text="Build full 8MB image...", command=self.build_full_image,
                   width=22).pack(side="left")
        ttk.Label(r2, text="<- 整合固件+文件，生成 M5Burner 可用整片镜像",
                  foreground="#555").pack(side="left", padx=8)
        r3 = ttk.Frame(af)
        r3.pack(fill="x")
        self.full_btn = ttk.Button(r3, text=">> FULL FLASH: firmware + files + auto CSV <<",
                                   command=self.full_flash)
        self.full_btn.pack(side="left", fill="x", expand=True)
        ttk.Button(r3, text="Read back...", command=self.read_back, width=14).pack(side="left", padx=6)

        lff = ttk.LabelFrame(self, text=" Log ", padding=(6, 4))
        lff.pack(fill="both", expand=True, padx=12, pady=(6, 10))
        self.logtext = tk.Text(lff, height=7, wrap="none", font=("Consolas", 10))
        self.logtext.pack(fill="both", expand=True)

        self.status = tk.StringVar(value="Ready")
        ttk.Label(self, textvariable=self.status, relief="sunken",
                  anchor="w", padding=(6, 2)).pack(fill="x", side="bottom")

    # ---- helpers -----------------------------------------------------------
    def _fw_summary(self):
        if not self.fw_dir:
            return "No firmware package found"
        v = self.manifest.get("version", "?")
        d = self.manifest.get("build_date", "?")
        if self.fw_source == "external":
            return "v%s  (%s)  source: EXTERNAL folder - %s" % (v, d, self.fw_dir)
        return "v%s  (%s)  source: BUNDLED (built into this exe)" % (v, d)

    def reload_firmware(self):
        self.fw_dir, self.fw_source = firmware_dir()
        self.manifest = load_manifest(self.fw_dir) if self.fw_dir else {}
        self.fw_var.set(self._fw_summary())
        self._refresh_tree()
        self._log("Firmware package reloaded: %s" % self._fw_summary())

    def open_fw_folder(self):
        d = self.fw_dir if self.fw_dir else EXE_DIR
        try:
            os.startfile(str(d))
        except Exception as e:
            messagebox.showinfo("Folder", str(d))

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

    def _require_port(self):
        port = self._port()
        if not port:
            messagebox.showwarning("No port", "Select a serial port first.")
            return None
        return port

    def _embedded_profiles(self):
        if not self.embed_var.get() or not self.fw_dir:
            return []
        names = self.manifest.get("embedded_profiles", ["sc55mk2.csv", "sc88pro.csv"])
        out = []
        for n in names:
            p = Path(self.fw_dir) / n
            if p.exists():
                out.append((str(p), n))
            else:
                self._log("WARNING: embedded profile missing: %s" % n)
        return out

    def _all_entries(self):
        return self.files + self._embedded_profiles()

    def _total_size(self):
        return sum(os.path.getsize(src) for src, _ in self._all_entries() if os.path.isfile(src))

    def _update_usage(self):
        total = self._total_size()
        pct = min(100, total * 100 // FS_SIZE)
        self.usage_var.set("%s / %s B  (%d%%)" % (
            format(total, ","), format(FS_SIZE, ","), pct))
        self.pb["value"] = pct
        if total > FS_SIZE:
            self.pb.configure(mode="determinate")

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
        entries = list(self.files)
        for src, arc in self._embedded_profiles():
            entries.append((src, arc))
        for src, arc in entries:
            origin = "built-in" if any(src == s for s, _ in self._embedded_profiles()) else Path(src).name
            try:
                sz = format(os.path.getsize(src), ",") + " B"
            except OSError:
                sz = "?"
            self.tree.insert("", "end", values=(arc, sz, origin))
        self._update_usage()

    # ---- file actions ------------------------------------------------------
    def add_midi(self):
        paths = filedialog.askopenfilenames(title="Select MIDI files",
                                            filetypes=[("MIDI files", "*.mid *.midi"), ("All files", "*.*")])
        if paths:
            self._add_paths(paths)

    def add_csv(self):
        paths = filedialog.askopenfilenames(title="Select CSV profiles",
                                            filetypes=[("CSV profiles", "*.csv"), ("All files", "*.*")])
        if paths:
            self._add_paths(paths)

    def add_folder(self):
        d = filedialog.askdirectory(title="Select folder (keeps subfolders)")
        if d:
            self._add_paths(Path(d).glob("*.*"), arcprefix=Path(d).name)

    def remove_selected(self):
        embedded = self._embedded_profiles()
        for item in self.tree.selection():
            idx = self.tree.index(item)
            if idx < len(self.files):
                del self.files[idx]
        self._refresh_tree()

    def clear_files(self):
        self.files.clear()
        self._refresh_tree()

    # ---- operations --------------------------------------------------------
    def _validate_fw(self):
        if not self.fw_dir:
            raise RuntimeError("Firmware package not found. Place a firmware/ folder next to the exe.")
        fm = self.manifest.get("files", {})
        needed = {
            "bootloader": fm.get("bootloader", "bootloader.bin"),
            "partitions": fm.get("partitions", "partitions.bin"),
            "app": fm.get("app", "firmware.bin"),
        }
        paths = {}
        for key, name in needed.items():
            p = Path(self.fw_dir) / name
            if not p.exists():
                raise RuntimeError("Firmware file missing: %s" % p)
            paths[key] = str(p)
        return paths

    def _build_image(self, out_path, log):
        mkfs = find_mklittlefs()
        if not mkfs:
            raise RuntimeError("mklittlefs.exe not found.")
        entries = self._all_entries()
        if not entries:
            raise RuntimeError("No files to package.")
        total = self._total_size()
        if total > FS_SIZE:
            raise RuntimeError("Files too large: %s B > %s B" % (format(total, ","), format(FS_SIZE, ",")))

        with tempfile.TemporaryDirectory(prefix="midmod_lfs_") as tmp:
            stage = Path(tmp)
            for src, arc in entries:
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

    def _merge_full_image(self, fw, littlefs_bin, out_path, log):
        """Merge bootloader + partitions + app + LittleFS into one 8MB image.

        This is the file M5Burner expects: flashed from offset 0x0 in one go.
        """
        esp = find_esptool()
        if not esp:
            raise RuntimeError("esptool.py not found. Install PlatformIO.")
        cmd = python_exe() + [esp, "--chip", "esp32", "merge_bin",
                              "--fill-flash-size", "8MB",
                              "--flash_mode", "dio", "--flash_size", "8MB",
                              "-o", str(out_path),
                              hex(BOOTLOADER_OFFSET), fw["bootloader"],
                              hex(PARTITIONS_OFFSET), fw["partitions"],
                              hex(APP_OFFSET), fw["app"],
                              hex(PARTITION_OFFSET), str(littlefs_bin)]
        log("Merging full 8MB image:")
        log("  bootloader @ 0x1000")
        log("  partitions @ 0x8000")
        log("  app        @ 0x10000")
        log("  littlefs   @ 0x410000")
        proc = subprocess.run(cmd, capture_output=True, text=True)
        if proc.stdout:
            log(proc.stdout.strip())
        if proc.returncode != 0:
            raise RuntimeError("merge_bin failed: %s" % proc.stderr.strip())
        return str(out_path)

    def _build_and_merge(self, out_path, log):
        """Build the LittleFS image from the current file list, then merge it
        with the firmware into a single 8MB image ready for M5Burner."""
        fw = self._validate_fw()
        lfs = Path(out_path).with_name(Path(out_path).stem + "_littlefs.bin")
        self._build_image(lfs, log)
        self._merge_full_image(fw, lfs, out_path, log)
        try:
            lfs.unlink()
        except OSError:
            pass
        size = Path(out_path).stat().st_size
        log("Full image ready: %s (%s bytes)" % (out_path, format(size, ",")))
        return str(out_path)

    def _backup_all(self, port, tag, log):
        if not self.backup_var.get():
            return
        base = EXE_DIR / ("backup_%s" % tag)
        base.mkdir(parents=True, exist_ok=True)
        log("Backing up current firmware + LittleFS to %s" % base)
        for name, off, size in (("bootloader", BOOTLOADER_OFFSET, 0x1000),
                                ("partitions", PARTITIONS_OFFSET, 0x1000),
                                ("app", APP_OFFSET, 0x400000),
                                ("littlefs", PARTITION_OFFSET, FS_SIZE)):
            out = base / (name + ".bin")
            self._run_esptool(["--port", port, "--baud", self.baud_var.get(),
                               "read_flash", hex(off), hex(size), str(out)], log)

    def build_image(self):
        out = filedialog.asksaveasfilename(title="Save LittleFS image",
                                           defaultextension=".bin",
                                           initialfile="littlefs_custom.bin",
                                           filetypes=[("Binary image", "*.bin")])
        if not out:
            return
        if not self._set_busy("Building image..."):
            return
        self.worker = Worker(lambda log: self._build_image(out, log), self.q)
        self.worker.start()

    def build_full_image(self):
        """Build a single 8MB image (firmware + LittleFS) for M5Burner."""
        if not self._all_entries():
            messagebox.showwarning("No files", "Add some files first.")
            return
        out = filedialog.asksaveasfilename(
            title="Save full 8MB image (firmware + LittleFS)",
            defaultextension=".bin",
            initialfile="midmod-plus2-full-8mb.bin",
            filetypes=[("Binary image", "*.bin")])
        if not out:
            return
        try:
            self._validate_fw()
        except Exception as e:
            messagebox.showerror("Firmware package", str(e))
            return
        if not self._set_busy("Building full 8MB image..."):
            return
        self.worker = Worker(lambda log: self._build_and_merge(out, log), self.q)
        self.worker.start()

    def flash_files(self):
        port = self._require_port()
        if not port:
            return

        def job(log):
            img = EXE_DIR / "littlefs_custom.bin"
            self._build_image(img, log)
            if self.backup_var.get():
                bak = EXE_DIR / "backup_littlefs.bin"
                log("Backing up current LittleFS to %s" % bak)
                self._run_esptool(["--port", port, "--baud", self.baud_var.get(),
                                   "read_flash", hex(PARTITION_OFFSET), hex(FS_SIZE), str(bak)], log)
            self._run_esptool(["--port", port, "--baud", self.baud_var.get(),
                               "write_flash", hex(PARTITION_OFFSET), str(img)], log)
            return "LittleFS flashed to %s" % port

        if self._set_busy("Flashing LittleFS..."):
            self.worker = Worker(job, self.q)
            self.worker.start()

    def flash_firmware(self):
        port = self._require_port()
        if not port:
            return
        try:
            fw = self._validate_fw()
        except Exception as e:
            messagebox.showerror("Firmware package", str(e))
            return
        if not messagebox.askyesno("Confirm", "Flash firmware to %s?\nBootloader, partitions and app will be replaced." % port):
            return

        def job(log):
            self._backup_all(port, "before_firmware", log)
            self._run_esptool(["--port", port, "--baud", self.baud_var.get(),
                               "write_flash",
                               hex(BOOTLOADER_OFFSET), fw["bootloader"],
                               hex(PARTITIONS_OFFSET), fw["partitions"],
                               hex(APP_OFFSET), fw["app"]], log)
            return "Firmware flashed to %s" % port

        if self._set_busy("Flashing firmware..."):
            self.worker = Worker(job, self.q)
            self.worker.start()

    def full_flash(self):
        port = self._require_port()
        if not port:
            return
        try:
            fw = self._validate_fw()
        except Exception as e:
            messagebox.showerror("Firmware package", str(e))
            return
        if not messagebox.askyesno("Confirm full flash",
                                   "Flash firmware + custom files to %s?\n\n"
                                   "This replaces bootloader, partitions, app and the entire LittleFS partition.\n"
                                   "Embedded CSVs: %s" %
                                   (port, ", ".join(n for _, n in self._embedded_profiles()) or "none")):
            return

        def job(log):
            self._backup_all(port, "before_full", log)
            img = EXE_DIR / "littlefs_custom.bin"
            self._build_image(img, log)
            self._run_esptool(["--port", port, "--baud", self.baud_var.get(),
                               "write_flash",
                               hex(BOOTLOADER_OFFSET), fw["bootloader"],
                               hex(PARTITIONS_OFFSET), fw["partitions"],
                               hex(APP_OFFSET), fw["app"],
                               hex(PARTITION_OFFSET), str(img)], log)
            return "Full flash complete on %s (firmware v%s)" % (port, self.manifest.get("version", "?"))

        if self._set_busy("Full flashing..."):
            self.worker = Worker(job, self.q)
            self.worker.start()

    def read_back(self):
        port = self._require_port()
        if not port:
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
            self.worker = Worker(job, self.q)
            self.worker.start()


def main():
    App().mainloop()


if __name__ == "__main__":
    main()
