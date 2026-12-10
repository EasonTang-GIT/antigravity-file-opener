# File Opener (Antigravity Plugin)

给 **Google Antigravity** 生成的文件加上类似 Codex 客户端的**内联「打开方式」卡片**：不用先点进内置预览器再二次跳转，直接在聊天流文件右侧一键用本地程序打开。

## 功能特点

- **聊天内联卡片（MCP App）**：每个生成的文件右侧带 **`打开 | ▾`** 组合按钮：
  - 点击 **`打开`**：直接用 Windows 系统默认应用打开文件
  - 点击 **`▾`**：展开菜单，支持：
    - 系统默认应用
    - 自动检测已安装的编辑器 / 浏览器（VS Code、Cursor、Typora、Google Chrome、Microsoft Edge）
    - 在资源管理器中定位（`explorer /select`）
    - 复制文件路径（原生 Win32 Unicode 剪贴板，完整支持中文路径）
    - Antigravity 内置预览（不支持时自动静默降级）
- **双保险自动触发**：内置常驻规则（`rules/AGENTS.md`）+ `PostToolUse` / `Stop` Hook 自动兜底，确保走 `write_file` 生成文件后都会弹出卡片。
- **零第三方依赖**：纯 Python 3 标准库后端 + 离线内联官方 `@modelcontextprotocol/ext-apps` SDK，无需 `pip install`，无需外网 CDN。

## 运行要求

- **操作系统**：Windows 10 / 11
- **Python 3**（命令行可直接运行 `python`，无需安装第三方包）
- **Google Antigravity**

## 安装方式

### 方式一：命令行一键安装（推荐）

```bash
agy plugin install https://github.com/EasonTang-GIT/antigravity-file-opener
```

### 方式二：手动下载安装（无需命令行）

1. 在本仓库页面点击右上角 **Code → Download ZIP** 下载并解压。
2. 将解压后的整个文件夹重命名为 `file-opener`，放到以下路径：
   ```text
   C:\Users\<你的用户名>\.gemini\config\plugins\file-opener\
   ```
   确保 `file-opener\` 目录里直接能看到 `plugin.json`（不要多套一层目录）。
3. 无需重启，Antigravity 会自动发现并加载插件；从下一轮对话开始，生成文件时会自动出现内联打开卡片。

## 管理与卸载

在 Antigravity 左侧 **Customizations（自定义）** 中找到 **File Opener**，可以随时一键启用、禁用或卸载。

## 目录结构

```text
file-opener/
├── plugin.json           # 插件清单
├── mcp_config.json       # 本地 stdio MCP Server 配置
├── hooks.json            # PostToolUse + Stop 兜底钩子
├── rules/AGENTS.md       # 常驻触发规则
├── bin/
│   ├── server.py         # 纯 Python 标准库 MCP App 服务端
│   └── hook_tracker.py   # 文件生成追踪与兜底脚本
├── ui/app.html           # 单文件自包含 MCP App 前端界面
└── assets/logo.svg       # 插件图标
```

## License

MIT
