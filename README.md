# MidMod for M5StickC PLUS2

**MidMod = Modifiable MIDI Module** 的 M5StickC PLUS2 移植版。

相对于 Cardputer 参考版，本固件做了三处针对性适配：

| 项目 | Cardputer 版 | 本版（Plus2） |
|---|---|---|
| 屏幕 | 240×135 横屏 | 同一套 UI，通过 `setRotation(1)` 把 135×240 竖屏转为 240×135 横屏 |
| 输入 | TCA8418 键盘 | A / B / 电源三键，单击、双击、长按、A+B 组合覆盖全部功能 |
| 存储 | microSD（SPI 四线） | 内置 4MB LittleFS 分区，`.mid` / `.csv` 用 `-t uploadfs` 上传 |

MIDI 核心（MidiEngine、Gs2SamProcessor、MidiSmfBridge、SmfPlayback）原样复用，未改动算法。

---

## 硬件连接

- **SAM2695（M5Stack Unit Synth）**：直接插 HY2.0-4P Grove 口。
  - `TX = GPIO32`，`RX = GPIO33`，波特率 31250（可在 `platformio.ini` 里改宏）
  - 5V / GND 由 Grove 口提供
- **声音**：完全由 Unit Synth 输出，不使用板载蜂鸣器。
- **文件**：无需 SD 卡；编译前把 `.mid` / `.csv` 放进 `data/`，用 `uploadfs` 写入 Flash。

> 注意：G35/G37/G39 是输入专用引脚，不要设为输出；长按电源键约 6 秒仍会硬件断电，本固件的“电源长按”只检测约 0.65 秒的短长按。

## 按键映射

### 文件浏览

| 操作 | 功能 |
|---|---|
| A 单击 | 打开目录 / 播放选中的 `.mid` |
| A 双击 | 从当前位置播放本目录全部 `.mid` |
| A 长按 | 显示 / 关闭操作指南 |
| B 单击 / 双击 | 下一项 / 上一项 |
| B 长按 | 下翻一页 |
| A+B 单击 | 上翻一页 |
| A+B 长按 | 切换 CSV 音色配置 |
| 电源 单击 | 返回上级目录 |
| 电源 长按 | 进入音量菜单（A=+8，B=-8，电源单击退出） |

### 播放中

| 操作 | 功能 |
|---|---|
| A 单击 | 暂停 / 继续 |
| A 双击 | 下一曲 |
| A 长按 | 显示 / 关闭操作指南 |
| B 单击 | 从头播放当前曲 |
| B 双击 | 上一曲 |
| B 长按 | 停止并返回浏览器 |
| A+B 单击 | 循环开关 |
| A+B 长按 | 切换 CSV 音色配置 |
| 电源 单击 | 停止并返回浏览器 |
| 电源 长按 | 进入音量菜单 |

双击/长按判定由 M5Unified 的 Button_Class 完成（单击判定会等待双击窗口，约 0.5 秒后触发）。

**音量菜单是例外**：为了调节灵敏，它用的是松开瞬间即触发的专用输入（`src/input/plus2_input.cpp` 的 `plus2VolumeInputUpdate()`），不等双击窗口。短按 A/B 立即 ±8；按住 A/B 超过 320ms 后每 90ms 连续步进，可以快速调到目标值；A+B 或电源键退出。进入菜单时电源键的松手不会被误判为退出。

## 构建与烧录

### 方式一：用 Flash Station（推荐，无需 PlatformIO）

双击项目根目录的 `MidMod-Flash-Station.exe`（v2.0 刷机工作站，Windows）。它内置了最新固件和两个音色 CSV，可以一键完成"固件 + 曲目 + 音色映射"的完整刷机，也支持只刷固件或只刷文件。详见 `docs/FLASH_STATION.md`。

> 仓库里不包含预编译的 `.bin` 文件（避免重复二进制占空间），exe 里已打包固件包；源码可用下面的方式重建。

### 方式二：用 PlatformIO 从源码构建

需要 PlatformIO Core（本机命令为 `python -m platformio`）。

```bat
BUILD.bat                 REM 只编译
FLASH.bat COM3            REM 编译 + 烧录固件
FLASH_FS.bat COM3         REM 上传 data/ 内的 .mid / .csv 到 LittleFS
```

等价命令：

```bash
python -m platformio run -d . -e stickcplus2
python -m platformio run -d . -e stickcplus2 -t upload --upload-port COM3
python -m platformio run -d . -e stickcplus2 -t uploadfs --upload-port COM3
```

编译产物在 `.pio/build/stickcplus2/`：

- `firmware.bin` → app 分区 0x10000
- `bootloader.bin` → 0x1000
- `partitions.bin` → 0x8000
- `littlefs.bin`（`-t buildfs` 生成）→ 0x410000

需要整片镜像时用 esptool 合并：

```bash
python <esptool.py> --chip esp32 merge_bin --fill-flash-size 8MB --flash_mode dio --flash_size 8MB \
  -o merged.bin 0x1000 bootloader.bin 0x8000 partitions.bin 0x10000 firmware.bin 0x410000 littlefs.bin
```

> `platformio.ini` 里设置了 `board_build.filesystem = littlefs`，生成的镜像是 `littlefs.bin`（不是 SPIFFS）。

### 升级 Flash Station 内置固件

把新编译的三个 bin 放进 `tools/firmware/`，更新 `manifest.json` 的版本号即可；也可把 `firmware/` 文件夹放到 exe 同目录来覆盖内置包，无需重打包工具。详见 `docs/FLASH_STATION.md`。

## 分区与限制

`partitions_plus2_8mb.csv`：

| 分区 | 偏移 | 大小 | 用途 |
|---|---|---|---|
| nvs | 0x9000 | 20KB | 系统 NVS |
| phy_init | 0xF000 | 4KB | 射频校准 |
| factory | 0x10000 | 4MB | 应用（含日文字体数据） |
| spiffs | 0x410000 | 约 4MB | LittleFS：`.mid` / `.csv` |

编译结果：Flash 约 3.38 / 4.19 MB（80.7%），静态 RAM 91,316 / 327,680 字节（27.9%）。

### PSRAM 的使用

StickC Plus2 的 ESP32-PICO-V3-02 带 2MB 内置 PSRAM。**必须在 `platformio.ini` 里加 `-DBOARD_HAS_PSRAM -mfix-esp32-psram-cache-issue` 两个编译宏**（实测：只靠 SDK 默认的 `CONFIG_SPIRAM=1` 不够，`psramFound()` 会返回 0）。固件把两块最占内存的数据放到外部 RAM：

| 数据 | 大小 | 位置 | 代码 |
|---|---|---|---|
| UI 画布（240×135×2B） | ~64 KB | PSRAM（`g_canvas.setPsram(psramFound())`） | `src/ui/plus2_ui.cpp` |
| 文件列表 | 512 项 × 260B ≈ 133 KB | PSRAM（`ps_malloc`） | `src/main.cpp` |

启动日志可确认：
```
[PSRAM] found=1 free=2095103 bytes
[PSRAM] filelist 512 entries in external RAM
```

若 `psramFound()` 为 false（例如换到无 PSRAM 的板子），文件列表自动回退到内部 RAM 的 64 项静态数组，固件仍可运行。

限制：
- 每个目录最多列出 **512 个条目**（PSRAM 可用时）；无 PSRAM 时回退为 64。
- 根目录最多 16 个 CSV profile。
- 只识别 `.mid` 扩展名；SMF format 0/1、非 SMPTE division。

## 目录结构

```
src/main.cpp              宿主：初始化、浏览器、按键分发、LittleFS
src/ui/plus2_ui.cpp       240×135 琥珀色 UI（横屏）
src/input/plus2_input.cpp 三键手势 → 语义事件
src/smf/*                 SMF 播放/预扫描（SdFat → MidModFs 适配）
lib/MidModStorage/*       LittleFS → SdFat 兼容层
lib/MD_MIDIFile/*         MD_MIDIFile 2.6.0 本地副本（改用 MidModFs）
lib/MidiEngine/*          通用 MIDI 引擎
lib/Gs2SamProcessor/*     GS → SAM2695 转换
lib/MidiPlaybackApi/*     UI 控制边界
lib/MidiSmfBridge/*       跨轨 SysEx 重组
data/*                    预置 sc55mk2.csv / sc88pro.csv / 测试 MIDI
tools/flash_tool.py       Flash Station v2.0 源码
tools/firmware/           固件包清单（manifest.json + 音色 CSV，bin 不入库）
MidMod-Flash-Station.exe  可刷机的单文件工具（内置固件）
```

## 许可证

GPL-3.0，继承自 MidMod 原项目；第三方库遵循各自许可证。
