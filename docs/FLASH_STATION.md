# MidMod Flash Station v2.0 使用说明

**`MidMod-Flash-Station.exe`**（项目根目录）是 v1.x `MidMod-LittleFS-Manager` 的升级版。它不再只是传文件，而是把固件和 LittleFS 文件一起管起来的完整刷机工具。

## 相比 v1.x 的新功能

1. **内置最新固件**：bootloader / partitions / app 三个镜像已打包进 exe，不用再找 `release/` 目录
2. **自动嵌入音色 CSV**：每次生成 LittleFS 镜像都会自动加入 `sc55mk2.csv` 和 `sc88pro.csv`，不用手动添加
3. **完整刷机**：一键同时写入固件 + 你的 MIDI/CSV 文件 + 内置音色映射
4. **免重打包升级**：把新的 `firmware/` 文件夹放在 exe 旁边即可替换内置固件，工具不用重新编译
5. **版本显示**：窗口顶部显示当前固件包版本、日期、来源（BUNDLED 内置 / EXTERNAL 外部）
6. **完整备份**：刷机前可把 bootloader/partitions/app/LittleFS 四个分区全部备份下来

## 界面导览

- **Firmware package**：显示固件包版本与来源；`Reload` 重新读取，`Open folder` 打开固件目录
- **Files to install into LittleFS**：文件列表。标 `built-in` 的两行是自动嵌入的 CSV，不可删除但可关闭
- **Auto-embed 2 tone CSVs**：勾选框，控制是否自动嵌入两个 CSV（默认开）
- **Actions**：
  - `1. Build image...` — 只生成 LittleFS 镜像文件，不刷机
  - `2. Flash files only` — 只刷 LittleFS，不动固件
  - `Flash firmware only` — 只刷固件三个分区，不动文件
  - `>> FULL FLASH <<` — 固件 + 文件 + 内置 CSV 一次刷完（最常用）
  - `Read back...` — 把设备 LittleFS 分区读回成 bin

## 典型用法

### 首次刷机 / 升级固件

1. USB 接上 StickC Plus2，点 `Refresh` 选对应 COM 口
2. （可选）点 `Add MIDI...` 加入你的 `.mid` 文件
3. 确认 `Auto-embed 2 tone CSVs` 勾选
4. 点 `>> FULL FLASH <<`，确认后等待完成
5. 设备自动重启，串口日志应显示 `loaded /sc55mk2.csv`

### 只更新曲目，不动固件

1. 清空列表，加入新的 `.mid`
2. 点 `2. Flash files only`
3. 固件保持不变

### 以后固件升级（免重打包）

1. 在项目 `tools/firmware/` 目录更新固件文件（或复制一个新的 `firmware/` 文件夹到 exe 旁边）
2. 确保 `manifest.json` 里的版本号和文件列表正确：

```json
{
  "version": "0.3.0-plus2",
  "build_date": "2027-01-01",
  "files": {
    "bootloader": "bootloader.bin",
    "partitions": "partitions.bin",
    "app": "firmware.bin"
  },
  "embedded_profiles": ["sc55mk2.csv", "sc88pro.csv"]
}
```

3. 重新打开工具，窗口顶部会显示 `source: EXTERNAL folder` 和新版本号
4. 点 `>> FULL FLASH <<`

> 优先级：exe 同目录的 `firmware/` 文件夹 > exe 内置的固件包。删除外部 `firmware/` 文件夹即恢复内置版本。

## 固件包目录结构

```
tools/firmware/
├── manifest.json     版本清单
├── bootloader.bin    @ 0x1000
├── partitions.bin    @ 0x8000
├── firmware.bin      @ 0x10000 (app)
├── sc55mk2.csv       自动嵌入 LittleFS 根目录
└── sc88pro.csv       自动嵌入 LittleFS 根目录
```

## 生成固件包

新固件编译完成后：

```bash
python -m platformio run -d E:/AI_PROD/MidMod-StickCPlus2 -e stickcplus2
cp .pio/build/stickcplus2/{bootloader,partitions,firmware}.bin tools/firmware/
# 编辑 tools/firmware/manifest.json 的版本号与日期
```

然后重新打包 exe（如果要把新固件内置进去）：

```bat
cd tools
py -m PyInstaller --noconfirm --onefile --windowed --name "MidMod-Flash-Station" --add-binary "C:/Users/dx/.platformio/packages/tool-mklittlefs/mklittlefs.exe;." --add-data "firmware;firmware" flash_tool.py
```

## 常见问题

**Firmware package 显示 No firmware package found** — exe 同目录和内置包都缺 `manifest.json`。检查 `tools/firmware/` 是否完整。

**刷机失败** — 降低波特率到 921600 或 115200 再试；确认 USB 线是数据线、CH9102 驱动已装。

**不想嵌入 CSV？** — 取消勾选 `Auto-embed 2 tone CSVs`，两个 built-in 行会从列表消失，也不会写入镜像。注意：没有 CSV 时固件会回退到内置的 SC-55mkII 映射，仍能正常工作。

**备份在哪？** — exe 同目录的 `backup_before_full/` 等文件夹，含四个分区的 bin 文件，可原样写回恢复。
