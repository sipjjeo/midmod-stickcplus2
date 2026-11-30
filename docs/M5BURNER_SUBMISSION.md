# M5Burner 固件发布填写内容

本文按 M5Burner 发布表单的字段顺序，给出可直接复制粘贴的填写内容。

---

## 1. 固件名称 *

```
MidMod - Modifiable MIDI Module (StickC Plus2)
```

> 若名称有长度限制，可用短版：`MidMod MIDI (StickC Plus2)`

---

## 2. 固件类型 *

截图可见选项：工具、游戏、安全研究、物联网与通信、物联网与自动化、Home Assistant、机器视觉与 AI、爬虫与挖掘、蓝牙与串口、传感器与仪表、登录与艺术。

建议勾选：

- **工具**
- **蓝牙与串口**（固件通过 UART 驱动 SAM2695 音源，符合此分类；若「展开更多」里有「音乐 / 音频」，可改选它或同时勾选）

---

## 3. 适配设备 *

```
M5StickC PLUS2
```

---

## 4. 固件描述 *

以下为 Markdown 内容，可直接粘贴（表单右上角有 `Markdown · Preview` 切换）：

```markdown
# MidMod — Modifiable MIDI Module

MidMod 是一个可"改写 MIDI 数据"的小型 MIDI 模块。它不是简单地播放 MIDI，而是在输入 MIDI 送往音源前，按目标音源的特性做音色映射、鼓组重映射与 SysEx/CC 转换，让为 GS / SC-55 / SC-88Pro 编写的曲子在 SAM2695 上获得正确的声音。

本固件是 **M5StickC PLUS2** 的移植版，配套 **M5Stack Unit Synth (SAM2695)** 使用。

## 主要功能

- **SMF 播放**：支持格式 0 / 1 的 `.mid` 文件，多轨、Tempo 变化、跨轨 SysEx 重组
- **音色映射**：GS → SAM2695 音色/鼓组转换，内置 SC-55mkII 规则，可加载自定义 CSV 配置
- **CSV 音色配置**：音色、音色族、鼓组、鼓音符规则均可编辑，无需重编译固件
- **琥珀色 UI**：240×135 横屏文件浏览器、播放状态、进度条、MIDI 音符频谱
- **UTF-8 支持**：日文/中文曲名与文件夹名可正常显示
- **LittleFS 存储**：文件存在芯片内部的 4MB 数据分区，无需 microSD 卡
- **PSRAM 优化**：UI 画布与文件列表放在外部 RAM，单目录最多 512 个条目
- **配套工具**：Windows 图形工具 `MidMod-Flash-Station.exe` v2.0，内置固件与两个音色 CSV，可一键完成"固件 + 曲目 + 音色映射"完整刷机，支持自定义曲目、固件热替换与分区备份

## 硬件连接

- M5Stack Unit Synth (SAM2695) 插到 HY2.0-4P Grove 口
- UART：TX = GPIO32，RX = GPIO33，波特率 31250
- 声音由 Unit Synth 输出，不使用板载蜂鸣器

## 按键操作

| 操作 | 文件浏览 | 播放中 |
|---|---|---|
| A 单击 | 打开 / 播放 | 暂停 / 继续 |
| A 双击 | 播放目录全部 | 下一曲 |
| A 长按 | 帮助 | 帮助 |
| B 单击 / 双击 | 下移 / 上移 | 曲头 / 上一曲 |
| B 长按 | 下翻页 | 停止返回 |
| A+B 单击 / 长按 | 上翻页 / 切换音色配置 | 循环开关 / 切换音色配置 |
| 电源 单击 / 长按 | 返回上级 / 音量菜单 | 停止返回 / 音量菜单 |

音量菜单：A/B 单击即时 ±8，按住 A/B 自动连调，A+B 或电源键退出。

## 文件与存储

- 分区：4MB 应用 + 4MB LittleFS
- `.mid` 与 `.csv` 放在 LittleFS **根目录**；CSV 音色配置必须放根目录才能被识别
- 可用 `MidMod-Flash-Station.exe` 图形工具传文件（自动嵌入两个音色 CSV），或用 PlatformIO 的 `uploadfs`

## 空白启动说明

首次启动若无 CSV，会使用内置 SC-55mkII 映射；把 `sc55mk2.csv` 放入根目录后会自动加载。

## 源码与许可

GPL-3.0。基于 Layer812 的 smfPC 扩展而来，第三方库遵循各自许可证。
```

---

## 5. 版本

```
0.2.0-plus2
```

---

## 6. 项目链接

```
https://github.com/sipjjeo/midmod-stickcplus2
```

仓库已公开，源码、文档、刷机工具源码都在里面。固件与刷机工具的**可直接下载版本**在 Releases：

```
https://github.com/sipjjeo/midmod-stickcplus2/releases/tag/v0.2.0-plus2
```

> M5Burner 若要求填写固件的直链（下载 URL），用 Release 里的整片镜像：
> `https://github.com/sipjjeo/midmod-stickcplus2/releases/download/v0.2.0-plus2/midmod-plus2-merged-8mb.bin`
>
> 刷机工具直链：
> `https://github.com/sipjjeo/midmod-stickcplus2/releases/download/v0.2.0-plus2/MidMod-Flash-Station.exe`

---

## 7. 版本说明 *

以下为 Markdown 内容：

```markdown
### v0.2.0-plus2

首个公开发布版本，针对 M5StickC PLUS2 的完整适配（已在真机烧录验证）：

- 新增 Plus2 移植：240×135 横屏 UI、A/B/电源三键完整手势映射（单击/双击/长按/A+B 组合）
- 改用内置 LittleFS 存储 `.mid` 与 `.csv`，无需 microSD 卡
- 内置 SC-55mkII 音色映射，支持加载自定义 CSV profile（最多 16 个）
- PSRAM 支持（已实测 `found=1`）：UI 画布与 512 项文件列表放入外部 RAM
- 音量调节优化：松开即响应，按住自动连调，进入/退出无误触
- 配套发布 Windows 图形工具 Flash Station v2.0：内置固件 + 自动嵌入两个音色 CSV + 一键完整刷机 + 固件包热替换 + 分区备份
- GitHub Release 提供整片镜像、分区固件、LittleFS 镜像与刷机工具的可直接下载版本
```

---

## 8. 封面图 *

需要上传一张图片（表单右侧，支持拖拽/粘贴/选择文件）。

**已备好成品图**：`docs/MidMod-Plus2-cover.png`（1536×952，约 1.6:1）

图中是一台橙色 M5StickC PLUS2 + Unit Synth，屏幕显示 MidMod 的琥珀色文件浏览与频谱界面，正是本固件配套的硬件组合。直接把这张图拖进表单右侧的封面图区域即可。

> 注：这是 AI 生成的概念图，不是实机照片。如果你有真实设备的照片，用它更有说服力。原 Cardputer 项目的 `../MidMod-Cardputer/midmod.png` 是 Cardputer 实机照，设备型号不符，不建议用作本固件封面。

---

## 上传前检查清单

- [ ] 固件二进制：从 `MidMod-Flash-Station.exe` 内置的 `tools/firmware/` 提取，或用 PlatformIO 编译后从 `.pio/build/stickcplus2/` 取 `firmware.bin` + `bootloader.bin` + `partitions.bin`，并用 `-t buildfs` 生成 `littlefs.bin`
- [ ] 需要整片镜像时用 esptool `merge_bin` 合并四个分区（命令见 README）
- [ ] 确认设备型号选的是 **M5StickC PLUS2**，不是 StickC-Plus 或 Cardputer
- [ ] 封面图：`docs/MidMod-Plus2-cover.png`
- [ ] 项目链接填本仓库地址：`https://github.com/sipjjeo/midmod-stickcplus2`
