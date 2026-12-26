# 九启 AI Skills

**[Read the skill](skills/gq-readiness-free/SKILL.md) · [Offline catalog](docs/index.html) · [License](LICENSE.md)**

The Jiuqi skill directs users to a free high-tech enterprise application readiness self-check. The assessment runs on the external site. Users decide there whether to request a full report or consultation.

九启高企免费自测技能引导用户前往外部页面查看基础结论。用户可在页面上自主选择是否申请完整报告或人工咨询。

## Quick start · 快速使用

Download the repository and open `docs/index.html` in a browser to search offline by name, category or tag. For agent use, choose a tagged release and follow your host’s skill import instructions.

下载仓库后用浏览器打开 `docs/index.html`，即可离线搜索并按分类或标签筛选。导入技能时，请选用固定版本并遵循对应平台的导入说明。

| Path · 路径 | Contents · 内容 |
| --- | --- |
| [skills](skills/) | Source instructions and example checks · 技能母版与模拟案例 |
| [catalog.json](catalog.json) | Platform metadata · 平台元数据 |
| [distributions](distributions/) | Six generated candidates · 六个平台候选 |
| [tools](tools/) / [tests](tests/) | Build and validation · 构建与校验 |

Run in a Git checkout with Python 3.10–3.12 and the standard library. 在 Git 工作区使用 Python 标准库执行以下命令。

```sh
python3 -m tools.validate
python3 -m tools.generate_catalog --check
python3 tools/build_distributions.py --check
python3 -m unittest discover -v
```

Run `python3 -m tools.generate_catalog` to refresh the viewer. The validator accepts flat YAML with one string per key, including `name` and `description`. Only exact generated copies may repeat a source name.

更新目录请运行 `python3 -m tools.generate_catalog`。技能头部使用扁平 YAML，每行一项字符串，必填名称和描述。仅经校验的生成副本可与源技能同名。

## Release status · 版本状态

状态：`tagged_release_source`。这是“九启高企免费自测”的公开技能源码目录，仓库地址为 <https://github.com/alexfengrui/ai-skills-public>。首个正式版本固定为 `gq-readiness-free-v0.1.0`；未配置平台发布凭据，也未触发任何平台上传或发布。

## 这套目录解决什么

本目录把“九启高企免费自测”的公开薄入口作为唯一母版维护，再确定性生成 SkillHub、Meyo、ClawHub、ModelScope、袋袋（ProFY）与 OpenAI 的平台候选。以后修改技能行为时，只改 `skills/gq-readiness-free/SKILL.md`，运行构建与校验后，由同一个 Git 标签生成各平台固定版本，避免多个本地副本逐渐不一致。

公开技能只负责：

- 识别用户是否想做高企申报准备度自测；
- 立即给出免费的九启 H5 入口；
- 说明基础结论免费、完整报告和人工咨询由用户自愿选择；
- 拒绝“包过”、代填、在聊天中收材料或联系方式等不安全行为。

公开包不包含高企判定代码、评分规则明细、H5 源码、后台接口、数据库、客户资料、密钥，也不接入九启 B/S 或 CRM。

## 目录

```text
skills/gq-readiness-free/                 唯一人工维护的技能母版与模拟验收案例
distributions/skillhub/                   由母版生成的 SkillHub 平台目录
distributions/meyo/                       由母版生成的 Meyo 平台目录
distributions/clawhub/                    由母版生成的 ClawHub 平台目录
distributions/modelscope/                 由母版生成的 ModelScope 平台目录
distributions/profy/                      由母版生成的袋袋（ProFY）平台目录
distributions/openai/                     由母版生成的 OpenAI Skills-only Plugin
tools/build_distributions.py              一致性检查与可复现 ZIP 构建
.github/workflows/validate.yml            每次 PR 和 main 更新只做校验
.github/workflows/build-release-candidates.yml
                                           发布标签生成六个平台候选，不提交平台
.github/workflows/publish-clawhub.yml      PR 只 dry-run；手工或发布标签才允许发布
```

## 许可证边界

本仓库内的公开薄入口、说明和构建工具使用 `MIT-0`。这只覆盖本仓库实际公开的文件；核心规则、评分实现、H5 与后台代码继续为 Proprietary，苏州九启企业管理咨询有限公司保留相应权利。平台或使用者不会因为取得本技能而取得九启核心产品代码、规则、数据或商标授权。

## 本地校验与打包

在 Git 工作区检查已提交的平台目录是否与母版一致，并运行打包、模拟验收案例和公开边界测试（仅需 Python 标准库）：

```bash
python3 tools/build_distributions.py --check
python3 -m unittest discover -v
```

在一个不存在的新目录生成六个固定 ZIP 和清单：

```bash
python3 tools/build_distributions.py --output /tmp/gq-skill-release
```

构建器会固定 ZIP 成员顺序、时间戳和权限。同一份源码重复构建应得到相同 SHA-256。SkillHub、Meyo、ClawHub、ModelScope 和袋袋（ProFY）的 ZIP 根目录都只有 `SKILL.md`；OpenAI 候选保持 `.codex-plugin/plugin.json` 加一个 Skill 的结构。

## GitHub 与平台更新原则

普通推送只运行校验，不自动发布平台。正式版本使用 `gq-readiness-free-v<版本>` 标签：

- ClawHub：首个 `0.1.0` 仍按精确候选与一次性计划受控发布；公开与安装验证完成后，才设置仓库 Secret `CLAWHUB_TOKEN` 和变量 `CLAWHUB_INITIAL_RELEASE_DONE=true`，后续连续补丁标签可由官方 reusable workflow 自动更新；
- SkillHub：当前 CLI 只接收目录或 ZIP，所以 Git 标签只生成候选，仍需受控执行平台“更新”；
- Meyo、ModelScope、OpenAI：生成同一标签的候选，平台提交与审核分别留回执；
- 袋袋（ProFY）：个人技能安装优先使用独立活动码的锁定本地候选；当前 GitHub 导入界面只接受仓库 URL，未见路径、tag 或自动同步字段。创作者审核通过且新版本进入公开 Git 标签后，再以固定版本执行导入或更新，不把普通 push 当自动更新；
- 直接从 GitHub 安装：必须固定 tag 或 commit，不使用漂移的 `main` 作为正式版本身份。

GitHub 登录、ClawHub 登录、仓库关联和平台自动同步是不同状态，不能因为账号名称相同就视为已关联。首个市场条目、审核、公开可见和安装可用也仍是独立门禁。

ClawHub 官方工作流默认由平台决定新版本或下一补丁版本，所以不能用它直接播种首个 `0.1.0`，也不能跳号发布 minor/major。遇到版本跳级时回到精确发布计划，不让标签名和平台版本静默分叉。

## 支持

- 发布主体：苏州九启企业管理咨询有限公司
- 品牌：九启咨询
- 支持邮箱：`75410638@qq.com`
- 官网：<https://051297.com/>

请勿通过普通邮件或第三方聊天发送完整申报材料、财务表、人员信息或其他敏感原件。
