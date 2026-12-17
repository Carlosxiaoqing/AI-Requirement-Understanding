# 需求理解与推进专家

面向腾讯 WorkBuddy 国内版的专家与技能包，帮助用户补充背景、核对材料、理解需求、拆分步骤，并通过自然对话更新待办和复盘记录。

## 下载 v1.3.0

- [下载专家 ZIP 包](https://github.com/Carlosxiaoqing/AI-Requirement-Understanding/raw/refs/heads/main/downloads/workbuddy-requirement-companion-v1.3.0.zip)
- [下载兼容技能 ZIP 包](https://github.com/Carlosxiaoqing/AI-Requirement-Understanding/raw/refs/heads/main/downloads/workbuddy-requirement-companion-skill-v1.3.0.zip)
- [安装与测试说明](experts/requirement-companion/先读我.md)
- [文件 SHA-256 校验值](downloads/SHA256SUMS.txt)

专家包适用于支持相应专家或插件导入格式的入口。兼容技能包供“创建专家＋上传技能”的安装方式使用，配合包内的 `专家说明.txt` 配置角色说明。具体操作见安装说明。

## 能力

- 根据当前信息缺口渐进提问，帮助用户提供内部流程依据和相关材料。
- 优先用 WorkBuddy 浏览器操作读取共享的页面或打开用户指定的链接，按需使用 WebMCP 并保留来源。
- 解读 Office、PDF、文本、Markdown、CSV 和 EML，保留来源位置及读取疑点。
- 用简单语言解释目标和卡点，拆分具体动作、完成条件及前置关系。
- 根据自然语言反馈更新勾选框，区分进行中、等待、受阻和完成。
- 保存独立事项记录，支持接续、当前全貌、复盘和经验整理。

## 网页读取与缺口核对

专家优先使用本次会话已共享的目标页。仅在授权、隔离和目标都能核实的情况下，才用可选窗口读取结构化数据。无法确认时跳过该通道。每轮报告正文、状态、讨论和附件的读取范围，关键材料未读时暂缓受影响的决定。底层访问控制依赖宿主和浏览器，脚本只根据输入信号提供建议。

## 验证范围

文件解析、状态保存及连接配置已通过 55 项自动检查，8 种格式的虚构示例已完成提取。另通过 8 个脚本自检和 4 个本地浏览器场景，包括空列表停止和安全刷新后读取。完整记录见[测试报告](experts/requirement-companion/docs/测试报告.md)。

## 如何读网页

首次需要本机 Chrome 但尚未连接时，专家会在对话中给出官方插件链接和安装步骤。回复「装好了」即可接续原任务。专家会区分浏览器连接、目标页共享和网站登录三种情况。

1. 使用新版专家新建对话。升级用户若仍选中了旧版「网页上下文 WebMCP」（`rc-webmcp`），请在本次任务取消勾选。
2. 使用 WorkBuddy 桌面端的浏览器操作（Browser Use），按需安装[腾讯官方 Chrome 扩展](https://chromewebstore.google.com/detail/workbuddy/ajnnogdfpilbhkeggdjlcokgglijmdde?hl=zh-CN)。
3. 将链接发给专家，让它打开并解释任务。要读取已有标签页的当前状态，请把该标签页共享给 WorkBuddy。

日常阅读无需手动开启远程调试。扩展的安装、标签页共享和网站登录仍受用户权限控制。可选的 WebMCP 配置会另开专用 Chrome，用户可能需要在新窗口登录。普通页面阅读和结构化工具调用分别记录。详细步骤见[网页连接指南](experts/requirement-companion/skills/rc-web-context/references/connection-guide.md)。

WorkBuddy 客户端导入、工具权限和真实登录网站的调用仍需实测。联网、文件读写和扫描件 OCR 依赖宿主提供的工具能力。[格式依据与兼容范围](experts/requirement-companion/docs/format-and-validation.md)

## 源文件与测试

专家角色、六项技能、脚本、虚构样例及测试位于 `experts/requirement-companion/`。

```sh
cd experts/requirement-companion
python -m unittest discover -s tests -v
```

Office 与 PDF 解析依赖列在 `skills/rc-document-evidence/requirements.txt`。复现打包时运行以下命令。

```sh
python tools/build_bundle.py --out ../../build
```
