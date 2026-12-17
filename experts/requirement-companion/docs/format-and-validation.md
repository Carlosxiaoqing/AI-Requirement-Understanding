# 包结构依据与兼容范围

本包面向腾讯 WorkBuddy 国内版，采用官方专家包文档中的 `.codebuddy-plugin/plugin.json`、`agents/`、`skills/`、头像等结构。专家清单使用 `expertType: agent`，主角色由 `agentName` 及 `settings.json` 指定。

结构经过 JSON、YAML、路径和资源完整性检查。新版专家包及 MCP 配置仍需在用户当前 WorkBuddy 客户端完成导入和工具开放验证。原专家包结构依据下列可核对示例，具体版本的上传限制以实际客户端为准。

**用于交叉核对的公开资料**

- 官方专家包配置文档提供基础目录、必填字段、Agent 定义、MCP 依赖、头像与行业分类。v1.3.0 按此校验核心字段，分类使用 `10-ProjectQuality`。[官方配置说明](https://open.workbuddy.cn/docs/expert)
- 社区公开的单专家包示例，包含清单、角色文件与技能注册。固定核对版本为 `4600d6675933abf4123f55b6917f0dc42d1620c3`。[单专家清单](https://github.com/adsorgcn/WorkBuddy/blob/4600d6675933abf4123f55b6917f0dc42d1620c3/experts/ilang-wechat-awesome/.codebuddy-plugin/plugin.json)
- 同一项目的打包脚本将专家目录作为 ZIP 的顶层目录。该脚本还包含作者项目自己的内容检查规则，本包只参考其文件结构和打包层级。[打包实现](https://github.com/adsorgcn/WorkBuddy/blob/4600d6675933abf4123f55b6917f0dc42d1620c3/scripts/build_packages.py)
- 社区同步的 WorkBuddy 专家目录中，同样可见单专家清单结构。核对版本为 `b26868825e8cb1bb0d9ffb181bd2252dc8f410bd`。[同步示例](https://github.com/ahang1598/doubao-workbuddy-qwenwork-skills/blob/b26868825e8cb1bb0d9ffb181bd2252dc8f410bd/workbuddy/experts/academic-expert/.codebuddy-plugin/plugin.json)
- 独立专家项目包含 `settings.json` 的主角色选择方式，核对版本为 `138938704f0914fd59cc9017f08ff5459d69392e`。[主角色设置](https://github.com/liangdabiao/workbuddy-expert-cross-border-growth/blob/138938704f0914fd59cc9017f08ff5459d69392e/settings.json)

专家的工作方法、技能正文、脚本和示例为本次编写。上述链接用于说明格式核对依据，未将其他专家的业务指令或外部服务需求加入本包。

**兼容技能包**

另提供 `rc-all-in-one/SKILL.md` 为入口的单技能 ZIP。它在同一技能中附带六项流程及脚本，可供提供技能上传与自定义专家的客户端使用。主包的 `专家说明.txt` 可直接用于角色指令字段。

两种包共享核心内容。专家包的主角色可以按需读取分别注册的六项技能，兼容包通过单技能入口读取内部对应资源。实际激活、资源读取路径和工具权限需要在 WorkBuddy 中验证。

**宿主集成条件**

v1.3.0 不声明 MCP 依赖，根目录也没有会被自动加载的 `.mcp.json`。普通网页读取优先使用 WorkBuddy 已提供的 Browser Use。官方扩展仅操作本地会话打开或用户明确共享的标签页。工具权限由宿主分配，具体版本是否向专家开放及其授权提示仍需实测。

两种包的 `connections/` 均提供可选的独立 WebMCP 窗口配置，固定使用 `chrome-devtools-mcp@1.16.0`。该窗口的 MCP 传输及两个演示页面的工具调用已经验证。配置方式和官方扩展链接见网页连接指南。

`skills/rc-web-context/scripts/detect_channels.py` 使用 Python 标准库，根据宿主提供的观测选择下一步。它不连接浏览器，不能独立验证宿主权限。可选的 channels.json 只存短期提示。信号与缓存规则见网页技能的 references/channel-signals.md。

第三方业务数据的写入、后台提醒和原生勾选组件取决于宿主及网站提供的对应能力。当前测试覆盖见测试报告。
