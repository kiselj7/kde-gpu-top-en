<h1 align="center">kde-gpu-top — English Localization</h1>

English translation of the KDE Plasma 6 GPU monitor widget originally created by [haoyn231](https://github.com/haoyn231/kde-gpu-top).

![English UI](kde-gpu-top-v0.2.0-en1.jpg)

<h1 align="center">About this version</h1>

This repository contains the same functionality as the original `kde-gpu-top` v0.2.0, but with all user-facing strings, comments, and docstrings translated from Chinese to English. No functional changes were made.

<h1 align="center">Features</h1>

- Zero-overhead GPU monitoring for AMD (amdgpu) and Intel (i915/xe) on KDE Plasma 6.
- Panel display: GPU load, VRAM/GTT usage.
- Popup: sensors (temperature, power, clocks, voltage), 60-second history graph, process list.
- Direct kernel sysfs/hwmon/fdinfo reads — no external tools, no root required.
- D3 suspend zero-wake protection.

<h1 align="center">Installation</h1>

1. Download `kde-gpu-top-v0.2.0-en.tar.gz` from Releases.
2. Extract to your Plasma plasmoids directory:
   ```bash
   mkdir -p ~/.local/share/plasma/plasmoids
   tar -xzf kde-gpu-top-v0.2.0-en.tar.gz -C ~/.local/share/plasma/plasmoids
   chmod +x ~/.local/share/plasma/plasmoids/org.hao.gputop/contents/scripts/gpu-topd.py
3. Restart Plasma:
bash
systemctl --user restart plasma-plasmashell.service

4. Add the widget: right-click desktop → "Add Widgets" → search "GPU Monitor".

<h1 align="center">Requirements</h1>

* KDE Plasma 6 (Qt 6.5+)
* python3 (standard library only)

<h1 align="center">Credits</h1>

* Original author: haoyn231
* License: MIT

<h1 align="center">Original project</h1>
https://github.com/haoyn231/kde-gpu-top

======================================================================================================

  <div align="center">
  <h1 align="center">kde-gpu-top</h1>
  <p align="center">KDE Plasma 6 零负担多显卡面板监视器：支持 AMD / Intel（NVIDIA 接口预留），面板预览与弹窗切卡联动</p>
  <p align="center"><a href="README.en.md">English</a> | 中文</p>

  <a href="https://github.com/haoyn231/kde-gpu-top/releases/latest"><img src="https://img.shields.io/github/v/release/haoyn231/kde-gpu-top?display_name=tag&label=Version&color=blue" alt="Version"></a>
  <a href="./LICENSE"><img src="https://img.shields.io/badge/License-MIT-green" alt="MIT License"></a>
  <img src="https://img.shields.io/badge/Plasma-6-1D99F3" alt="KDE Plasma 6">
  <img src="https://img.shields.io/badge/Qt-6.5%2B-41CD52" alt="Qt 6.5+">
  <img src="https://img.shields.io/badge/Python-3-3776AB" alt="Python 3">
  <img src="https://img.shields.io/badge/Linux-x86__64-informational" alt="Linux x86_64">
  <br>
  <a href="https://github.com/haoyn231/kde-gpu-top/stargazers"><img src="https://img.shields.io/github/stars/haoyn231/kde-gpu-top.svg" alt="GitHub stars"></a>
</div>

---

<p align="center">
  <img width="70%" src="./docs/images/screenshot.png" alt="kde-gpu-top 弹窗：多卡切换条、负载环、显存/共享内存、趋势曲线、自适应传感器与进程占用">
</p>

<p align="center"><sub>多卡切换条、环形负载表、显存/共享内存条、60 秒趋势、自适应传感器网格与进程列表</sub></p>

KDE Plasma 6 面板小程序（Plasmoid）：在菜单栏零负担预览选中显卡的负载与显存（或核显共享内存）占用，点开后可预览全部显卡并一键切换查看各卡的传感器详情与进程占用。配色完全跟随系统明暗主题。

实现参考了 [kde-perfmon](https://github.com/haoyn231/kde-perfmon) 的 `CompactRepresentation` / 进程列表交互，以及 [DankMaterialShell (DMS)](https://github.com/AvengeMedia/DankMaterialShell) 的列表刷新策略。整个小组件由纯 QML 与零外部依赖的 Python 标准库守护进程组成，无需编译 C++ 插件。

- **零外部 CLI 依赖、零子进程 fork**：直接读取 Linux 内核 `sysfs`、`hwmon`、`intel-rapl` 与 `/proc/<pid>/fdinfo`，无需安装 `amdgpu_top`，也无需为 `intel_gpu_top` 配置 root 权限。
- **D3 休眠零唤醒保护**：采集硬件传感器前先检查 `power/runtime_status`，处于 `suspended` 的副卡/独显直接跳过读取，绝不唤醒省电中的显卡。
- **多卡预览与菜单栏联动**：单守护进程一次采集全部 GPU 并各自维护 60 秒历史曲线；弹窗顶部点击任一显卡，弹窗与菜单栏同步切换并按稳定 PCI 地址持久化。

## 支持厂商

| 厂商 | 采集方式 | 权限要求 | 覆盖指标 | 状态 |
| --- | --- | --- | --- | --- |
| **AMD** (`amdgpu`) | 纯内核 `sysfs` + `hwmon` + `DRM fdinfo` | 普通用户 | GFX/Memory/Media 负载、VRAM/GTT、边温/结温/显存温、PPT 功耗、风扇、SCLK/MCLK/FCLK、电压、PCIe、进程列表 | **已支持** |
| **Intel** (`i915` / `xe`) | 纯内核 `sysfs` + `DRM fdinfo` + `hwmon`/`RAPL` | 普通用户（免 root） | 引擎/RC6 负载、共享内存/独立 VRAM、GT 频率、功耗（RAPL uncore / hwmon）、温度/风扇（Arc 独显）、进程列表 | **已支持** |
| **NVIDIA** | `ctypes` 进程内调用 `libnvidia-ml.so.1`（NVML） | 普通用户 | 架构与接口已预留（`providers/nvidia.py`），二期接入 | **二期预留** |

## 功能亮点

- 面板显示「图标 + GPU 负载 + 显存/共享内存占用」（可切换百分比或实际容量）；负载 ≥70% 变黄、≥90% 变红；休眠态显示 `Zzz`
- 点击 GPU 数字按 GPU 占用打开进程列表，点击 VRAM/MEM 数字按显存占用打开，再点一次关闭
- 悬停 Tooltip 展示当前选中卡详情，多卡时顺带列出其余显卡的实时摘要
- 检测到 2 张及以上显卡时，弹窗顶部自动出现多卡切换条，展示每张卡的简称与实时负载，点击即切零延迟
- 弹窗内传感器网格随显卡能力自适应调整（独显 8 格完整指标，核显自动精简为 4 格单行并自动将「显存」标签切换为「共享内存 / 内存」）
- 进程列表采用按 PID 对账的增量刷新，无闪烁；向下滚动时自动冻结为静态表格（`已暂停 · 回到顶部`），不打断阅读；点击行展开完整命令行、`PPID`、GTT 与媒体引擎占用
- 全部颜色绑定 `Kirigami.Theme`，明暗主题与系统强调色切换即时生效

## 安装（KDE Plasma 6）

### 方式一：从 Release 安装（推荐）

Release 包是**纯 QML + Python 脚本**，无需编译，也没有外部 CLI 依赖。

1. 系统要求：KDE Plasma 6（Qt 6.5+）、`python3`（仅标准库）。
2. 从 [Releases](https://github.com/haoyn231/kde-gpu-top/releases) 下载 `kde-gpu-top-vX.Y.Z.tar.gz` 和对应的 `.sha256` 文件，并校验：
   ```bash
   sha256sum -c kde-gpu-top-v0.2.0.tar.gz.sha256
   ```
3. 解压到当前用户的 Plasma 小程序目录：
   ```bash
   mkdir -p ~/.local/share/plasma/plasmoids
   tar -xzf kde-gpu-top-v0.2.0.tar.gz -C ~/.local/share/plasma/plasmoids
   chmod +x ~/.local/share/plasma/plasmoids/org.hao.gputop/contents/scripts/gpu-topd.py
   ```
4. 让 Plasma 重新加载小程序：
   ```bash
   systemctl --user restart plasma-plasmashell.service
   ```
5. 添加小组件：右键面板 → **进入编辑模式**（或「添加小组件」）→ 搜索 **GPU 监视器** / **GPU Monitor** → 拖到面板上。

> **从旧版 `kde-amdgpu-top`（`org.hao.amdgputop`）迁移**：v0.2.0 彻底更名为 `org.hao.gputop`。请先在面板移除旧的「AMD GPU 监视器」并删除 `~/.local/share/plasma/plasmoids/org.hao.amdgputop`（或使用源码 `./install.sh` 自动停用清理旧进程），再添加新的「GPU 监视器」。

### 方式二：从源码安装

```bash
git clone https://github.com/haoyn231/kde-gpu-top.git
cd kde-gpu-top
./install.sh --restart
```

开发时可使用软链接安装（改完代码重启 plasmashell 即生效）：

```bash
./install.sh --symlink --restart
```

卸载：

```bash
./uninstall.sh
```

## 使用

- 面板中显示当前选中显卡的负载与显存/共享内存占用；点击 GPU 数字按 GPU 占用排序打开弹窗，点击 VRAM/MEM 数字按显存排序打开，再次点击关闭。
- 移动位置：右键面板 → 进入编辑模式，直接拖动（采用 `TapHandler`，不吞拖动事件）。
- 多卡切换：检测到多张显卡时，弹窗顶部显示切换条；点击任一显卡即可立即切换查看，菜单栏显示同步更新并记住选择（按稳定 PCI 地址持久化）。
- 进程列表：
  - 点击 `显存`（核显下为 `内存`）/ `GPU` 切换排序列，再点一次翻转升/降序；
  - 停在列表最顶上时每秒实时刷新；向下滚动后自动冻结并显示 `已暂停 · 回到顶部`，点击提示或滚回顶部恢复实时；
  - 点击任意进程行展开完整命令行、`PPID`、GTT、媒体引擎占用与显存占比。
- 右键小组件 → 配置：可调整刷新间隔、显存显示方式（百分比 / 实际容量）、进程显示条数、默认排序与面板显示项。

## 数据语义与零负担采集

- **单进程零 fork**：后端守护进程 `gpu-topd.py` 纯 Python 标准库常驻运行，每秒将全部 GPU 的最新状态原子写入 `$XDG_RUNTIME_DIR/kde-gpu-top/snapshot.json`（Schema v2），QML 端以短命 `cat` 轮询并按时间戳去重。
- **超低 CPU 开销**：对 `/proc/<pid>/fd` 使用 `readlink` 过滤仅保留 `/dev/dri/*` 句柄并缓存已知 DRI fd，按 `(pid, drm-pdev, drm-client-id)` 严格去重；实测 AMD RX 9070 + Intel Arrow Lake-S 双卡全量采集稳态仅需约 **5~6 ms/帧**（< 0.6% 单核 CPU）。
- **零唤醒保护**：每帧先读 `device/power/runtime_status`，对处于 `suspended` 状态的独显直接跳过 `hwmon` / `pp_dpm` 读取，不干扰笔记本或副卡的 D3 省电。
- **自动退出防孤儿**：守护进程在 `plasmashell` 退出、超过 90 秒无心跳（小组件被移除）或收到 `SIGTERM` 时自动清理退出。

## 主题与截图

所有前景色、底色、边框与强调色均绑定 `Kirigami.Theme`（`textColor`、`highlightColor`、`neutralTextColor`、`negativeTextColor`），运行期间切换明暗配色即时生效。

顶部主展示图 `docs/images/screenshot.png` 是以 `QT_SCALE_FACTOR=2` 浅色主题离屏渲染真实弹窗、再合成到模糊壁纸圆角投影卡片上的 2 倍图；运行 `./tools/render-preview.sh` 会输出当前主题下的 1 倍原始截图并覆盖 `docs/images/`。

## 开发与测试

```bash
# 单元测试（纯 mock，不依赖真实显卡）
python3 tests/test_backend.py

# 单帧实机采集调试
python3 package/contents/scripts/gpu-topd.py --once

# QML 静态检查
/usr/lib/qt6/bin/qmllint -I /usr/lib/qt6/qml package/contents/ui/*.qml package/contents/ui/config/*.qml

# 离屏渲染弹窗、面板与错误态截图到 docs/images/
./tools/render-preview.sh

# 本地构建 Release 压缩包与校验文件到 dist/
./tools/build-release.sh
```

目录结构：

```text
package/
  metadata.json               Plasma 小程序元数据 (org.hao.gputop)
  contents/config/            main.xml + 配置入口
  contents/scripts/
    gpu-topd.py               多卡采集守护进程入口
    gputop/                   discovery / fdinfo / sysfs_utils / providers (amd, intel, nvidia)
  contents/ui/                main / 面板 / 弹窗 / 进程表 / 图表组件 …
tests/test_backend.py         多厂商后端单元测试
tools/                        离屏渲染工具与 Release 打包脚本
docs/releases/                版本 Release 文档与模板
install.sh / uninstall.sh     源码安装与卸载
```

## 常见问题

- **数字一直不动**：检查采集进程状态 `~/.local/share/plasma/plasmoids/org.hao.gputop/contents/scripts/gpu-topd.py --status`，日志位于 `~/.cache/kde-gpu-top/daemon.log`。
- **Intel 核显功耗显示空白**：部分发行版默认将 `/sys/class/powercap/intel-rapl:0:1/energy_uj` 权限限制为仅 root 可读；其余指标（负载、共享内存、频率、进程列表）仍可正常显示。
- **副卡显示「休眠」**：这是 D3 零唤醒保护机制生效的表现，有程序使用该显卡时会自动恢复实时传感器读取。
- **面板上被裁掉一截**：面板较窄时可在配置中关闭「显示 GPU / VRAM 文字标签」或隐藏不常用指标。

## License

MIT，见 [LICENSE](LICENSE)。
