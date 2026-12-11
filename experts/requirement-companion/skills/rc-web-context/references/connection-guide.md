# 连接器配置与检查

专家通过 WorkBuddy 实际开放的 MCP 工具获取网页上下文。通用桥接组件固定使用 `chrome-devtools-mcp@1.16.0`。

## 运行条件

- WorkBuddy 当前版本支持自定义 MCP 服务，并能把工具开放给本专家。
- 本机 Node.js 满足 `^20.19.0 || ^22.12.0 || >=23`，可执行 `npx` 并访问 npm。
- Chrome 150 或更新版本。该桥接版本的 WebMCP 工具需要浏览器启用 `WebMCP` 功能。
- 用户在同一个浏览器配置中登录所需网站，并具有目标事项的访问权限。

以上条件来自桥接组件 1.16.0 的实际 CLI 与包元数据。后续升级组件时需重新核对版本要求。

## 浏览器准备

1. 在 Chrome 打开 `chrome://flags/#enable-webmcp-testing`，按实际界面启用 WebMCP 并重新启动浏览器。
2. 在 Chrome 打开 `chrome://inspect/#remote-debugging`，启用远程调试连接。
3. 打开用户希望读取的工作台页面并完成登录。
4. 连接器通过 `--autoConnect` 连接时，按 Chrome 的提示确认允许连接。

连接器可以访问所连接浏览器配置中的页面，用户应在用于本次工作的浏览器配置中授权。多个配置同时打开时，需核对实际连接的配置和页面。

## WorkBuddy 配置

主专家包通过 `plugin.json` 的 `dependencies.mcpServers` 指向根目录 `.mcp.json`，并附带连接引导卡片的名称、描述和图标。配置采用官方专家包文档中的 `mcpServers` 结构，包含本地 `stdio` 服务命令。按官方规范，召唤时会引导连接声明的 MCP。当前客户端的实际导入与连接行为仍需验收。

如果需要手动添加，在 WorkBuddy 左侧进入“专家·技能·连接器 → 连接器”，点击右上角“自定义连接器”。使用包内 `connections/workbuddy-mcp.json`，它采用顶层 `mcpServers` 的配置结构。界面要求填写单个服务时，填写如下内容。

```text
名称 rc-webmcp
命令 npx
参数 -y chrome-devtools-mcp@1.16.0 --autoConnect --categoryExperimentalWebmcp=true --no-usage-statistics
```

Windows 客户端若无法直接启动 `npx`，使用 `connections/workbuddy-mcp-windows.json`，其中命令为 `cmd`，参数以 `/c npx` 开始。界面是否要求逐项填写参数，以该版本为准。

保留已有连接器配置，只添加 `rc-webmcp` 服务。连接成功后，检查是否能看到 `list_pages`、`list_webmcp_tools`、`execute_webmcp_tool`。宿主可能为这些名字添加服务名前缀。

新建或继续专家任务时，在输入框左下角的“+ → 连接器”中启用此连接器。MCP 声明中的 `auth.type: none` 表示本地桥接服务本身无需 API Token，目标网站仍需浏览器登录及对应权限。

## 专家中的验证提示

> 请使用网页上下文技能检查当前连接状态。列出可见页面，定位我指定的页面，发现它提供的 WebMCP 工具。读取当前事项的目标、正文、相关消息和附件清单，告诉我实际读到的范围，再提出一个最影响下一步的问题。

只有在实际发现对应工具后才调用。接通网站前，可以用包内演示页和 `tools/verify_webmcp.py` 验证通用链路。演示页只返回虚构摘要。

## 故障定位

| 观察结果 | 核对内容 |
| --- | --- |
| 找不到 `npx` | Node.js 版本、启动命令路径、Windows 是否需要 `cmd /c` |
| 连接器启动但看不到浏览器 | Chrome 是否已经运行、远程调试是否启用、是否允许本次连接 |
| 能列页面但没有 WebMCP 工具 | Chrome 版本与功能开关、页面是否加载、登录及站点工具注册情况 |
| 工具发现成功但读取报错 | 具体错误、必填参数、资源编号类型、登录和目标事项权限 |
| 能读取摘要但缺少讨论或附件 | 网站是否提供相应读取工具、分页是否完整、附件是否实际下载和解析 |

以具体错误定位问题。连接状态、网站注册状态和实际内容覆盖分别报告。

## 依据

- 上游工具说明列出了通用工具发现与执行接口。[工具参考](https://github.com/ChromeDevTools/chrome-devtools-mcp/blob/main/docs/tool-reference.md#webmcp)
- 上游连接说明描述了 Chrome 现有会话的 `--autoConnect` 方式。[连接已有浏览器](https://github.com/ChromeDevTools/chrome-devtools-mcp/blob/main/docs/advanced-usage.md#connecting-to-a-running-chrome-instance)
- WorkBuddy 官方专家包说明提供 `dependencies.mcpServers`、根目录 `.mcp.json` 和连接引导元信息格式。[官方专家包配置](https://open.workbuddy.cn/docs/expert)
- WorkBuddy 官方连接器说明提供自定义连接器入口及任务中启用连接器的方式。[官方连接器说明](https://www.workbuddy.cn/docs/workbuddy/From-Beginner-to-Expert-Guide/Function-Description/Connector)
