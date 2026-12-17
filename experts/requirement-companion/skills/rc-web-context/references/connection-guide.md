# 用 WorkBuddy 看网页

## 日常使用

在腾讯 WorkBuddy 桌面端启用浏览器操作（Browser Use），用打开任务的 Chrome 访问[腾讯官方 Chrome 扩展](https://chromewebstore.google.com/detail/workbuddy/ajnnogdfpilbhkeggdjlcokgglijmdde?hl=zh-CN)。确认提供方是 Tencent Workbuddy，点击「添加至 Chrome」，按提示确认。保持桌面端运行，回复专家「装好了」，让它继续刚才的读取任务。已安装且能用时直接开始。

- 有任务链接时，发给专家并说「请用浏览器打开这个链接，讲清楚对方让我做什么、我先做什么」。由 Browser Use 打开的页面可供本次会话操作。
- 想读已经打开的页面，包括还没保存的内容时，通过官方扩展把目标标签页共享给会话，再说「帮我看这个页面」。新开相同网址可能看不到草稿、筛选或展开状态。
- 停在登录页时，在正在使用的窗口登录。权限、会话有效期和确认提示由客户端、浏览器及网站决定。官方扩展通过 Native Messaging 与桌面端通信，页面读取无需手动打开 Chrome 远程调试。
- 旧版升级后若仍提示连接「网页上下文 WebMCP」，检查本次对话是否还启用了旧的 `rc-webmcp`。取消勾选旧连接器，用更新后的专家新建对话。无需删除其他连接器。此前仅为旧包开启的远程调试可以关掉。

没有浏览器操作工具时，可在桌面端确认该工具是否开放给本次对话，或者直接发任务截图。普通网页阅读能覆盖页面呈现的内容。官方扩展说明未承诺提供 WebMCP 工具发现接口。

## 仅在需要结构化 WebMCP 调用时使用独立窗口

两种包均附带可选配置。日常网页阅读可以跳过本节。只在当前事项已经授权，且宿主或本次实际启动记录能确认独立范围时，才允许使用网页工具。

1. 需要支持自定义 MCP 的客户端、Chrome 150+、可运行 npx 的 Node.js（^20.19.0、^22.12.0 或 >=23）及 npm 访问能力。
2. 在 WorkBuddy「专家·技能·连接器 → 连接器 → 自定义连接器」中添加 `connections/workbuddy-mcp.json` 中的 `rc-webmcp-window`。Windows 若无法直接启动 npx，可用 `connections/workbuddy-mcp-windows.json`。选其中一个，保留已有服务。若界面只收单个服务配置，填写该服务的 command 和 args。
3. 在任务的连接器列表中启用它，发送「请用 WebMCP 独立窗口打开这个任务链接，读取正文、状态和讨论，告诉我实际读到了哪些内容」。首次访问可能需要在新窗口登录。这个窗口不会继承你日常浏览器的登录或未保存内容。

固定的 chrome-devtools-mcp@1.16.0 自行启动专用 Chrome，使用进程管道连接，并仅在该窗口启动参数中启用 WebMCP。默认配置目录由该组件管理，后续能否沿用登录取决于站点和配置。该配置可能复用独立浏览器资料，单看文件无法证明本次运行已隔离。若无法确认窗口范围，专家将跳过连接器并说明缺口，不会先列出全部标签页。该组件仍具备浏览器操作能力，专家按指令只进行必要读取。避免在此窗口处理无关敏感事项。无需更改日常浏览器的功能开关。

如果仅出现工具名，不能认定已读到正文。先确认目标页加载成功，再确认当前页面有可用查询工具，最后核对具体返回。网站没有提供相应工具时，可继续用获准的页面内容，并注明缺口。

## 参考

- [WorkBuddy 专家包与连接依赖](https://open.workbuddy.cn/docs/expert)
- [WorkBuddy 连接器](https://www.workbuddy.cn/docs/workbuddy/From-Beginner-to-Expert-Guide/Function-Description/Connector)
- [Chrome WebMCP](https://developer.chrome.com/docs/ai/webmcp)
- [Chrome DevTools MCP](https://github.com/ChromeDevTools/chrome-devtools-mcp)
