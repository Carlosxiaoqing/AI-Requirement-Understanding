# 包结构依据与兼容范围

本包面向腾讯 WorkBuddy 国内版，采用公开专家包中可核对的 `.codebuddy-plugin/plugin.json`、`agents/`、`skills/` 和头像结构。专家清单使用 `expertType: agent`，主角色由 `agentName` 及 `settings.json` 指定。

结构经过 JSON、YAML、路径和资源完整性检查，尚未在 WorkBuddy 客户端导入。当前云环境对官方文档站的访问返回代理 403，未取得可核实的官方上传契约。本包也没有使用你的客户端导出样本，因此不能据此确认所有版本的导入入口、文件大小限制或清单校验规则。

**用于交叉核对的公开资料**

- 社区公开的单专家包示例，包含清单、角色文件与技能注册。固定核对版本为 `4600d6675933abf4123f55b6917f0dc42d1620c3`。[单专家清单](https://github.com/adsorgcn/WorkBuddy/blob/4600d6675933abf4123f55b6917f0dc42d1620c3/experts/ilang-wechat-awesome/.codebuddy-plugin/plugin.json)
- 同一项目的打包脚本将专家目录作为 ZIP 的顶层目录。该脚本还包含作者项目自己的内容检查规则，本包只参考其文件结构和打包层级。[打包实现](https://github.com/adsorgcn/WorkBuddy/blob/4600d6675933abf4123f55b6917f0dc42d1620c3/scripts/build_packages.py)
- 社区同步的 WorkBuddy 专家目录中，同样可见单专家清单结构。核对版本为 `b26868825e8cb1bb0d9ffb181bd2252dc8f410bd`。[同步示例](https://github.com/ahang1598/doubao-workbuddy-qwenwork-skills/blob/b26868825e8cb1bb0d9ffb181bd2252dc8f410bd/workbuddy/experts/academic-expert/.codebuddy-plugin/plugin.json)
- 独立专家项目包含 `settings.json` 的主角色选择方式，核对版本为 `138938704f0914fd59cc9017f08ff5459d69392e`。[主角色设置](https://github.com/liangdabiao/workbuddy-expert-cross-border-growth/blob/138938704f0914fd59cc9017f08ff5459d69392e/settings.json)

专家的工作方法、技能正文、脚本和示例为本次编写。上述链接用于说明格式核对依据，未将其他专家的业务指令或外部服务需求加入本包。

**兼容技能包**

另提供 `rc-all-in-one/SKILL.md` 为入口的单技能 ZIP。它在同一技能中附带五项流程及脚本，可供提供技能上传与自定义专家的客户端使用。主包的 `专家说明.txt` 可直接用于角色指令字段。

两种包共享核心内容。专家包的主角色可以按需读取分别注册的五项技能，兼容包通过单技能入口读取内部对应资源。实际激活、资源读取路径和工具权限需要在 WorkBuddy 中验证。

**宿主集成条件**

当前版本提供对话与本地文件记录。WorkBuddy 的具体业务连接器、内网资料自动抓取、第三方待办数据库写入、后台主动提醒和原生勾选组件需要相应宿主能力及实际对接。当前包的测试范围见测试报告，用户可通过对话更新当前记录。
