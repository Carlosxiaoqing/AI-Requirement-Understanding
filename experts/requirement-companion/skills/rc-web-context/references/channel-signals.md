# 网页判定脚本的输入和输出

在宿主允许执行 Python 3.9+ 时，将下面的 JSON 结构通过标准输入传给 `python3 scripts/detect_channels.py --input -`，路径相对于网页技能。也支持 `--input 文件路径`。无参数或 `--selftest` 只运行自检。工具受限时直接按网页技能判断。不要让用户填写这些字段。

## 提供可核实的信号

每次只传当前观测。以下是已经读过普通页面、缺少状态、独立目标页有可用查询工具的虚构示例。

```json
{
  "browser_use_available": true,
  "has_target_url": true,
  "page_read_quality": "missing",
  "webmcp": {
    "connector_enabled": true,
    "authorized": true,
    "profile_isolated": true,
    "target_matches": true,
    "tools_listed": 3,
    "read_tool_available": true
  },
  "coverage": {
    "body": "full",
    "status": "unread",
    "discussion": "partial",
    "attachments_total": 9,
    "attachments_read": 0,
    "impact": "critical"
  }
}
```

- 布尔量只接受 JSON 的 true 或 false。未知就省略，不能照抄示例或用字符串代替。不要传原始链接、账号、标题、网页正文或凭据。
- `browser_use_available` 表示本次会话确实可用的浏览器操作，失败时设 `browser_failed`。只有用户提供明确可安全打开的 HTTP(S) 详情链接才设 `has_target_url`。已共享时用 `shared_target_page` 的 `visible` 和 `target_matches` 标记会话内可见且已匹配的目标。限定当前页设 `current_page_only`。拒绝或无权设 `access_denied`，需要登录设 `login_required`。
- `page_read_quality` 初始为 unread。普通读取后根据证据改为 ok、missing、conflict、complex 或 unknown。大量分页设 `large_payload`，用户点名验证网页工具设 `webmcp_requested`。完成补充读取后按覆盖范围汇报，不要重复用同一份观测调用。普通读取失败且需要其他通道时设 browser_failed，授权遭拒时设 access_denied 并停止。
- `webmcp` 下的 `connector_enabled`、`authorized`、`profile_isolated` 对应已启用、当前任务授权、本次专用范围已核实。必须先从可信的宿主范围或独立启动记录核实，不能根据连接器名、工具是否出现或标签数置为 true。意外发现越权页时只传 `visible_foreign_tabs` 的数量，不主动获取。未打开目标时省略 `target_matches`，明确不匹配则为 false。仅在核对目标之后填 `tools_listed` 数量，缺省表示尚未执行发现，0 表示本次成功发现但列表为空。只有工具用途、参数及读取范围都已核实才设 `read_tool_available`。
- 初次空列表时 `site_retry` 为 0。等待后重新发现设为 1。仅当 `page_ready` 和 `safe_to_reload` 有确切依据且 `unsaved_changes` 明确为 false 时才允许刷新一次。刷新后复核目标并设为 2，保持这个计数直到本次读取结束。失败时不要反复重新计数。
- 可选 `coverage` 的 body、status、discussion 取 full、partial、unread、unknown、absent 或 na。已读附件只计完成获取和解析核对的文件。总数不明省略 attachments_total。impact 根据任务目标和证据填 sufficient、minor、critical、conflict 或 unknown。由专家核实影响，脚本只生成摘要和下一步建议。

## 处理返回

`channel` 是本轮下一步，`refused` 为禁用原因，`reason`、`next_step` 和 `gaps` 供诊断。传入 coverage 时另返回摘要、影响和建议。

- browser_use_shared、browser_use_open 分别读取指定共享页或打开用户链接。再次判断时更新普通读取质量。
- webmcp_open 仅在已确认隔离的专用窗口定位目标。discover 发现对应页面的工具。retry_discovery 等待后复查。retry_reload 仅在上述条件下刷新。webmcp_window 表示可发起目标明确的只读查询。每步后重新核实范围。
- fallback、report、ask_user 分别表示停止尝试该通道并沿用普通结果、汇报覆盖范围、按缺口向用户请求必要信息。无权限时停止。网页技能中的安装引导只用于适用的连接故障。

## 可选缓存

默认不写入。若有可靠的会话及连接标识，可用 `--cache 事项目录 --reuse`，并在顶层提供 `scope` 对象，包含 session、site、task、connection 四个非空的本地代号。代号不含敏感信息。连接代号在登录、切换账号、重新共享、导航、重连或权限变化时必须更新，无法区分时关闭缓存。缓存只保存组合摘要、时间和工具发现标记。五分钟内同一目标已完成空列表重试时可跳过重复探测，用户明确要求再查时例外。仍须核实授权、隔离与目标。不要把 channels.json 写入 state.json。
