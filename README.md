# NOCTURNE · 本地游戏海报墙

一个本地优先的 Windows 游戏海报墙与启动面板。它把本地游戏目录、Steam/Playnite 元数据、收藏置顶、启动记录、存档目录识别和存档备份放到同一个深黑暖金 Web 界面里。

> 当前版本是 **源码预览版（alpha）**。服务只监听本机 `127.0.0.1`，不会把游戏库上传到云端；但它包含启动本地程序、打开目录和备份存档等高权限操作，请勿直接暴露到公网或不可信局域网。

## 功能

- 2:3 海报网格、宽幅焦点卡、最近玩过、全部、已安装和收藏视图。
- 本地游戏目录浅层扫描，避免把补丁、修改器、运行库和存档包误识别成游戏。
- 压缩包条目与“先解压再启动”提示。
- 收藏、置顶、手动绑定 exe、拖拽替换封面/横幅。
- 从海报墙启动本地游戏，并记录启动次数、最近启动时间和进程存活时长。
- 自动识别常见存档目录，支持在资源管理器中打开。
- 本地存档快照备份与还原。
- 可选合并 Playnite 导出的 `library.json`、封面和分类元数据。
- 原生 HTML/CSS/JS 前端，Python 标准库 HTTP 服务，不需要 Node 构建。

## 快速开始

### 1. 环境要求

- Windows 10/11
- Python 3.10 或更新版本
- Edge/Chrome 等现代浏览器

### 2. 安装依赖

在 PowerShell 或 Windows Terminal 中进入项目目录：

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

### 3. 配置游戏目录

复制示例配置：

```powershell
New-Item -ItemType Directory -Force data | Out-Null
Copy-Item config.example.json data\config.json
```

编辑 `data\config.json`，至少把 `gameRoots` 改成你自己的游戏根目录，例如：

```json
{
  "gameRoots": [
    "D:\\Games",
    "E:\\Games"
  ]
}
```

也可以使用环境变量覆盖配置：

- `NOCTURNE_PORT`
- `NOCTURNE_GAME_ROOTS`：多个目录用 `;` 分隔
- `NOCTURNE_PLAYNITE_LIBRARY_DIR`
- `NOCTURNE_STEAM_USERDATA_DIR`
- `NOCTURNE_STEAM_ID`
- `NOCTURNE_SAVE_BACKUP_DIR`

未配置真实游戏库时，程序会载入 `data/examples/demo-library.json` 中的虚构示例，方便先预览界面。

### 4. 启动

开发调试：

```powershell
python server.py
```

然后访问：

```text
http://127.0.0.1:8765
```

日常使用可双击：

```text
启动海报墙.bat
```

脚本会优先使用 `pythonw.exe` 静默启动服务，再以 Edge 应用窗口打开海报墙。

## Playnite 集成（可选）

NOCTURNE 不要求安装 Playnite。只配置 `gameRoots` 也可以扫描本地游戏。

如果你已经使用 Playnite，可以把 Playnite 库导出为 `data/library.json`，并在配置中填写：

```json
{
  "playniteLibraryDir": "%APPDATA%\\Playnite\\library",
  "playniteFilesDir": "%APPDATA%\\Playnite\\library\\files"
}
```

导出脚本和更完整的元数据同步流程仍在整理中；当前版本的核心运行数据是 `data/` 下的 JSON 文件。

## 存档功能说明

存档识别采用保守匹配策略，优先识别：

- `saves`、`save`、`savedata`、`存档` 等目录名；
- `%USERPROFILE%\Documents\My Games`；
- `%APPDATA%\RenPy`；
- Steam `userdata/<SteamID>/<AppID>/remote`；
- 游戏安装目录浅层的存档目录。

识别结果可能不完整，也可能出现误报。执行还原前，程序会尝试自动创建一次备份；重要存档仍建议另行手动备份。

## 目录结构

```text
.
├── server.py                 # 本地 HTTP API 与静态文件服务
├── start-server.ps1          # Windows 静默启动脚本
├── 启动海报墙.bat             # 双击入口
├── config.example.json       # 配置模板
├── requirements.txt
├── static/                   # 前端 HTML/CSS/JS 与 favicon
├── tools/
│   ├── scan_local_games.py   # 本地目录扫描
│   ├── detect_saves.py       # 存档目录识别
│   └── core_saves.py         # 存档备份/还原
├── media/                    # 运行时封面和上传图片（不提交用户文件）
└── data/
    ├── examples/             # 脱敏示例库
    └── config.json           # 本机私有配置（不提交）
```

## 隐私与安全

- 服务默认绑定 `127.0.0.1`。
- `data/config.json`、真实游戏库、游玩记录、存档路径和上传封面均被 `.gitignore` 排除。
- 不要把 `data/`、`media/covers/`、`media/heroes/` 或存档快照打包上传。
- `/api/launch`、`/api/open-folder`、`/api/open-save` 等接口没有远程身份认证，因此不要监听 `0.0.0.0`，也不要做公网端口映射。

## 开发检查

```powershell
python -m py_compile server.py tools\scan_local_games.py tools\detect_saves.py tools\core_saves.py
node --check static\app.js
```

启动后检查健康接口：

```powershell
Invoke-RestMethod http://127.0.0.1:8765/api/health
```

## 已知限制

- 目前主要适配 Windows 路径、Steam 协议和 Windows 桌面启动方式。
- 从游戏目录直接启动、未经过海报墙的游玩过程不会自动记录。
- 压缩包只做登记，不会自动解压安装。
- 尚未提供图形化首次启动向导和一键安装包。
- 游戏封面和元数据版权归对应权利人所有，仓库不内置商业游戏封面。

## 许可证

代码使用 [MIT License](LICENSE)。游戏名称、封面、商标和第三方元数据不随代码许可证授权。
