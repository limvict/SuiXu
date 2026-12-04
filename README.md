# 岁序（Suixu）

岁序是一款面向 Windows 的本地优先桌面日历与效率工具。基于 PyQt6 构建，支持月、周、年日历，农历与节假日、日程提醒、重要日子、考勤、番茄专注、心情记录、壁纸主题和月度回顾。

<p align="center">
  <img src="assets/app.png" alt="岁序应用图标" width="160">
</p>

> 当前版本：**3.0.1**

> 运行平台：**Windows 10 / 11**

> 项目语言：**Python 3.11+**

[![CI](https://github.com/limvict/SuiXu/actions/workflows/ci.yml/badge.svg)](https://github.com/limvict/SuiXu/actions/workflows/ci.yml)
[![Build & Release](https://github.com/limvict/SuiXu/actions/workflows/release.yml/badge.svg)](https://github.com/limvict/SuiXu/actions/workflows/release.yml)

## 核心功能

### 日历与日程

- 月、周、年视图，支持快速切换到今天
- 公历、农历、节假日、重要日子与心情标记
- 在周视图中通过拖拽创建、移动和调整日程时间
- 日程编辑、删除、提醒和重叠自动分列
- `Ctrl+K` 打开全局搜索，可搜索日程、重要日子、心情和常用操作

### 重要日子与提醒

- 管理公历或农历重要日子，并显示距离下一次事件的天数
- 支持置顶、强调色、周年计数和回到日历日期
- 日程到期提醒、久坐提醒、喝水提醒和番茄专注提醒

### 考勤与效率

- 上班、下班独立打卡，按当日规则启用或禁用
- 查看周、月考勤明细和本周出勤摘要
- 可选自动打卡，仅在应用运行期间生效
- 番茄钟、专注记录、每日心情和健康提醒
- 月度或年度回顾专注时长、考勤、心情与日程完成情况

### 个性化与桌面集成

- 浅色、深色、樱花主题
- 设置壁纸、文字遮罩和多图轮播
- 系统托盘、全局窗口唤醒、快捷键和窗口位置记忆
- 侧栏今日灵感（内置离线美文语料，无需联网）、每日运势（综合/星座/生肖）、天气与今日状态
- 支持开机启动和应用内更新
- 单实例运行：再次启动会唤出已有窗口，不重复创建进程

## 快速开始

### 使用安装包

前往 [GitHub Releases](https://github.com/limvict/SuiXu/releases) 下载最新的：

```text
Suixu_Setup_<版本号>.exe
```

运行安装包后即可启动“岁序”。安装程序支持桌面快捷方式和开机启动选项。

### 从源码运行

环境要求：

- Windows
- Python 3.11 或更高版本
- 网络连接（天气、节假日等在线功能；今日灵感使用内置语料，断网可用）

在仓库根目录执行：

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -e ".[dev]"
python main.py
```

也可以安装开发和打包依赖：

```powershell
python -m pip install -e ".[dev,build]"
```

## 目录结构

```text
Calendar/
├── assets/                  图标、主题资源和提示音
├── build/                   PyInstaller、Inno Setup 和版本资源配置
├── scripts/                 构建、版本、国际化和图标生成脚本
├── src/desktop_calendar/
│   ├── __main__.py          应用启动入口和单实例保护
│   ├── config/              配置、常量和界面文案
│   ├── contracts/           事件总线和数据接口
│   ├── core/                日程、考勤、提醒、农历和重要日子等业务逻辑
│   ├── infrastructure/      网络、平台能力、日志和更新实现
│   ├── ui/                  主窗口、主题、控件和对话框
│   └── utils/               通用工具
├── tests/                   pytest 自动化测试
├── main.py                  源码模式启动入口
└── pyproject.toml           项目、依赖和检查配置
```

## 数据与隐私

应用数据默认保存在：

```text
%APPDATA%\Suixu\
```

主要数据包括配置、日程、考勤、心情、专注记录、缓存和壁纸设置。首次启动会尝试从旧目录 `MyCalendarApp` 迁移数据。

- 数据写入使用原子 JSON 写入，降低写入中断造成损坏的风险
- 默认每天自动备份一次应用数据，保留最近 7 份
- 恢复备份前会创建当前状态快照
- 启动时会检查 JSON 数据完整性
- 天气、节假日等在线功能可能访问相应网络服务
- 今日灵感读取随包分发的 `assets/quote_corpus.json` 语料快照（约 620 KB），不联网；只有快照缺失时才回退本地接口

语料来源为 hitokoto 句库（CC0）、chinese-poetry（MIT）与网易云音乐公开热评，版权归原作者所有，仅供学习交流。

数据文件中设置了只读保护以减少意外手工修改。普通使用无需直接编辑；需要完整重置时可删除对应文件，应用会重新生成默认数据。

## 开发与测试

格式化和静态检查：

```powershell
ruff format --check .
ruff check .
lint-imports
```

运行测试：

```powershell
pytest -v
```

Linux 环境下运行 Qt 测试可使用：

```powershell
QT_QPA_PLATFORM=offscreen PYTHONUTF8=1 pytest -v
```

仓库还提供以下一致性检查：

```powershell
python scripts/check_version.py
python scripts/check_i18n.py
```

CI 会在 Ubuntu 和 Windows 上执行格式、Lint、依赖分层、国际化、版本一致性和测试检查。

## 构建与打包

### 生成独立可执行文件

安装打包依赖后运行：

```powershell
python -m pip install -e ".[build]"
python -m PyInstaller --noconfirm --clean --distpath release build/app.spec
```

产物位于：

```text
release\Suixu.exe
```

该程序包含 Qt WebEngine 等运行组件，因此体积可能明显大于普通桌面应用。

### 生成 Windows 安装包

需要安装 [Inno Setup 6.3+](https://jrsoftware.org/isdl.php)，并确保 `ISCC.exe` 可通过 `PATH` 或默认安装位置找到。

```powershell
python scripts/build.py 3.0.2
```

构建脚本会同步版本号、生成可执行文件、编译安装包、生成更新清单并校验产物。生成的文件位于：

```text
release\Suixu_Setup_<版本号>.exe
release\version.json
```

发布时应上传安装包和 `version.json`；裸 `Suixu.exe` 不作为发布资产。

## 图标资源

应用图标为主题感知资源，浅色、深色和樱花主题使用不同配色。

修改图标后运行：

```powershell
python scripts/make_icons.py
```

该脚本需要 Pillow，并会生成 `assets/app.ico`、应用预览图及各主题尺寸图标。

## 内置语料

「今日灵感」的句子来自 `assets/quote_corpus.json`（约 620 KB，6,478 条短句快照），随安装包分发，运行时不需要联网、也不需要本地服务。

语料快照更新后重新生成并提交产物：

```powershell
python scripts/build_quote_corpus.py "path/to/美文语料离线版.html"
```

脚本也接受采集产物 `data/corpus.json`。频道、长度、现代中文等筛选规则都在脚本里，改完重跑即可；应用侧只负责读取和取句。

## 架构约定

- 依赖方向：`__main__` → `ui` → `core` / `infrastructure` → `contracts` → `config` → `utils`
- 分层规则由 `pyproject.toml` 中的 import-linter 合约约束
- 主窗口按布局、导航、样式、状态、考勤和事件等职责拆分 mixin
- 界面文案集中在 `src/desktop_calendar/config/translations.py`
- 新增文案后运行 `python scripts/check_i18n.py`
- 新增可持久化数据时优先复用原子 JSON 写入逻辑

## 许可证

当前仓库尚未包含许可证文件，因此未公开声明具体开源许可证。
