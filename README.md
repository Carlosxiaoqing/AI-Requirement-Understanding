# 需求理解与推进专家

面向腾讯 WorkBuddy 国内版的专家与技能包，帮助用户补充背景、核对材料、理解需求、拆分步骤，并通过自然对话更新待办和复盘记录。

## 下载 v1.0.0

- [下载专家 ZIP 包](https://github.com/Carlosxiaoqing/AI-Requirement-Understanding/raw/refs/heads/main/downloads/workbuddy-requirement-companion-v1.0.0.zip)
- [下载兼容技能 ZIP 包](https://github.com/Carlosxiaoqing/AI-Requirement-Understanding/raw/refs/heads/main/downloads/workbuddy-requirement-companion-skill-v1.0.0.zip)
- [安装与测试说明](experts/requirement-companion/先读我.md)
- [文件 SHA-256 校验值](downloads/SHA256SUMS.txt)

专家包适用于支持相应专家或插件导入格式的入口。兼容技能包供“创建专家＋上传技能”的安装方式使用，配合包内的 `专家说明.txt` 配置角色说明。具体操作见安装说明。

## 能力

- 根据当前信息缺口渐进提问，帮助用户提供内部流程依据和相关材料。
- 解读 Office、PDF、文本、Markdown、CSV 和 EML，保留来源位置及读取疑点。
- 用简单语言解释目标和卡点，拆分具体动作、完成条件及前置关系。
- 根据自然语言反馈更新勾选框，区分进行中、等待、受阻和完成。
- 保存独立事项记录，支持接续、当前全貌、复盘和经验整理。

## 验证范围

文件解析和状态保存脚本已通过 29 项自动检查，8 种格式的虚构示例已完成提取。两种 ZIP 解压后的资源和命令行入口已验证。完整记录见[测试报告](experts/requirement-companion/docs/测试报告.md)。

包结构参照公开 WorkBuddy 专家示例，WorkBuddy 客户端导入和实际对话仍需实测。联网、文件读写和扫描件 OCR 依赖宿主提供的工具能力。[格式依据与兼容范围](experts/requirement-companion/docs/format-and-validation.md)

## 源文件与测试

专家角色、五项技能、脚本、虚构样例及测试位于 `experts/requirement-companion/`。

```sh
cd experts/requirement-companion
python -m unittest discover -s tests -v
```

Office 与 PDF 解析依赖列在 `skills/rc-document-evidence/requirements.txt`。复现打包时运行以下命令。

```sh
python tools/build_bundle.py --out <输出目录>
```
