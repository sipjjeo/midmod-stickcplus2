# M5Burner 填写内容 —— MIDI 定制版（v0.2.0-plus2-midi）

> 这是带预置游戏原声的定制版固件，固件本身与 v0.2.0-plus2 相同，区别在于 LittleFS 分区里预装了 75 首游戏 MIDI。

---

## 1. 版本 *

```
0.2.0-plus2-midi
```

---

## 2. 项目链接

```
https://github.com/sipjjeo/midmod-stickcplus2
```

配套的 GitHub Release（含全部可直接下载的固件与工具）：

```
https://github.com/sipjjeo/midmod-stickcplus2/releases/tag/v0.2.0-plus2-midi
```

整片镜像直链：
```
https://github.com/sipjjeo/midmod-stickcplus2/releases/download/v0.2.0-plus2-midi/MidMod-Plus2-v0.2.0-midi-8MB.bin
```

---

## 3. 版本说明 *

```markdown
### v0.2.0-plus2-midi —— 游戏原声预装版

本版本与 v0.2.0-plus2 的固件完全相同（同一份 `firmware.bin`），差别在于 **LittleFS 分区预装了 75 首经典游戏 MIDI**，刷完开机就能直接听，不用自己传文件。

#### 🎮 预装曲目（75 首）

| 目录 | 曲目数 | 说明 |
|---|---|---|
| `Doom 1 - Game Rip` | 23 | Intro / Inter / 各关卡 / Victory / Bunny |
| `Hexen 2 - Game Rip` | 16 | Casa / Egypt / Meso / Roma 三大关卡 |
| `Command & Conquer - Game Rip` | 8 | 战斗、演示、巡逻、无线电等 |
| `sc55` | 13 | SC-55mkII 官方演示曲 DEMO0001-0013 |
| `sc88` | 7 | SC-88Pro 官方演示曲 Y4002_01-07 |
| `sc8820` | 8 | SC-88Pro 扩展音色演示（爵士、摇滚、合唱等） |

另附各目录的 `index.html` / `info.txt` 说明文件（共 10 个）。

#### 🎨 音色映射

- 根目录内置 `sc55mk2.csv`（SC-55mkII → SAM2695 完整映射，开机自动加载）
- 根目录内置 `sc88pro.csv`（SC-88Pro 音色映射，运行时按 A+B 长按切换）
- 两份 CSV 均可在 LittleFS 根目录替换，**无需重新刷固件**

#### 🛠️ 配套工具

仓库提供 `MidMod-Flash-Station.exe`（Windows 图形刷机工具），内置固件与两个音色 CSV，可视化添加自定义 MIDI 并一键烧录，支持固件包热替换与分区备份。

#### 📦 镜像信息

- 文件：`midmod-plus2-midi-merged-8mb.bin`（8,388,608 字节，整片镜像，从 0x0 写入）
- SHA256：`d94b7a680d213675194631a34e0109a9d3a8eaf75dc9c5af9df3620d9162d5ae`
- 分区布局：bootloader @ 0x1000 / partitions @ 0x8000 / app @ 0x10000 / LittleFS @ 0x410000

#### ⚠️ 使用须知

- 需外接 **M5Stack Unit Synth (SAM2695)**：TX = GPIO32，RX = GPIO33，31250 波特率
- 电源键长按超过 6 秒会真·断电（无 USB 时），注意别按太久
- 音量菜单：A/B 单击即时 ±8，按住连调，A+B 或电源键退出
- 曲名较长时会截断显示，按 B 可翻页查看
```

---

## 4. 新版本固件包 *

上传这个文件（**已整合固件的整片镜像**）：

```
E:\AI_PROD\MidMod-StickCPlus2\MidMod-Plus2-v0.2.0-midi-8MB.bin
```

| 项目 | 值 |
|---|---|
| 大小 | 8,388,608 字节（整片 8MB） |
| SHA256 | `d94b7a680d213675194631a34e0109a9d3a8eaf75dc9c5af9df3620d9162d5ae` |
| 烧录方式 | M5Burner 直接选择本文件，从 0x0 一次性写入 |

镜像已包含全部四个分区，无需再单独刷固件或文件系统：

| 分区 | 偏移 | 内容 |
|---|---|---|
| bootloader | 0x1000 | ESP32 引导程序 |
| partitions | 0x8000 | 8MB 分区表 |
| app | 0x10000 | MidMod v0.2.0-plus2 固件（含 PSRAM 支持） |
| LittleFS | 0x410000 | 75 首游戏 MIDI + sc55mk2.csv + sc88pro.csv |

### 自己重新生成这个镜像

用 Flash Station v2.0 的 **Build full 8MB image...** 按钮即可一键生成（工具会把固件和你的文件列表整合成一个整片镜像）：

1. 添加 MIDI 文件（或 Add folder 添加整个游戏目录）
2. 点 **Build full 8MB image...**
3. 保存为 `.bin` → 直接上传到 M5Burner

> 这个按钮整合了 bootloader + partitions + app + 你选的文件，并自动把 `sc55mk2.csv` / `sc88pro.csv` 放进 LittleFS 根目录。

---

## 5. 可见性

选 **公开**（或按需选择"私有"）。

---

## 上传前检查

- [ ] 版本号填 `0.2.0-plus2-midi`
- [ ] 项目链接 `https://github.com/sipjjeo/midmod-stickcplus2`
- [ ] 版本说明粘贴上方第 3 节的 Markdown
- [ ] 固件包上传 `MidMod-Plus2-v0.2.0-midi-8MB.bin`（8,388,608 字节，**已整合固件的整片镜像**）
- [ ] 设备型号选 **M5StickC PLUS2**
- [ ] 封面图用 `docs/MidMod-Plus2-cover.png`（828KB）
- [ ] 可见性按需选择
