# 漫改总导演 · manhua-director

给 Codex 一集漫画，按原作写戏、调度多图动画、独立审片并无水印交付。也支持只审剧本、只做资产、局部返修和断点续做。

## 两个独立入口

| 需要什么 | 打开哪个 Skill | 何时加载另一块 |
|---|---|---|
| 读漫画、查镜头方法、对标画面 | [漫改总导演](manhua-director/SKILL.md) | 单人查阅只加载相关章节。正式制作或独审时调用三方协作 |
| 写作、工具开发等任务的分工与复核 | [三方协作](studio-collab/SKILL.md) | 可单独安装。传入自己项目的专业规范，无需加载漫改流程 |

只排班可以说「用 $studio-collab 给这份策划分工，先不外发」。完整制作仍从 $manhua-director 发起。两者共用同一份角色、轮次和权限规则。现有项目沿用原来的账本和素材目录。

### 如何接到其他项目

把专业 Skill 当作任务入口，协作模块负责调度。项目交给它固定编号、版本、目标、专业条款、可共享材料和预算。调度只在派单时打开对应助手，权限只覆盖该项。核验后把实际参与者、证据位置、剩余轮次和待确认项写回原项目。项目已有账本时沿用，避免出现两个进度版本。

| 按需调用 | 独立模块提供的入口 |
|---|---|
| 查谁来做、谁来审 | [分工与流程检查](studio-collab/scripts/coordination.py) |
| 发出任务 | [派单和模态核对](studio-collab/references/dispatch.md) |
| 限制读取、检查发布 | [权限与公开范围](studio-collab/references/privacy.md) |
| 接收结论和控制返工 | [独审与轮次](studio-collab/references/review.md) |

## 每一版都带着 Skill 做和审

同一项由两位不同的助手按同一套规范执行。制作和审核分别读取总导演、适用子 Skill 和引用文件，记录执行位置与独立证据。默认模型与方法持续沿用，直到用户明确更改。缺失规则时暂停该项。Claude 桌面普通聊天按限定清单实读本机原文并核对回执，Gemini 的文字派单自动携带本项条款。

[查看每个环节用哪些 Skill，以及如何验证](manhua-director/references/skill-use.md) · [从简报到独审的完整示例](manhua-director/references/collaboration.md#文字派单示例)

## 图文审核和本地授权

[图文对标流程](manhua-director/references/visual-review.md)说明如何查原图、区分文字与实物审核、记录逐图差距。每次先读本环节专业 Skill，提取制作与独审标准。只在用户明确指定作品、图样或情绪板等具体对标时按需查找参考，否则直接按专业标准和项目要求执行。图文任务本机使用 Pillow 验证图片。韩漫任务另需两套韩漫 Skill。纯文字无需图片依赖。

[Claude 桌面只读与 GitHub 公开检查](studio-collab/references/privacy.md)说明如何只开放指定版本的必要 Markdown、核实回执和审查发布内容。工具和测试可公开，本机目录、配置、素材和实际回执不随仓库分发。

## 三方工作流

| 角色 | 分工 |
|---|---|
| Codex · GPT-6.3 Astra | 总导演、分镜和剪辑。审剧本、视频与声音提示词、实际回片，负责预算、工具操作和交付 |
| 反重力 · Gemini 4 Neon 高 | 创意、小说、剧本及全部生成提示词。独立复核导演分镜，另开会话盲审剪辑和导出片 |
| Claude 桌面普通聊天 · Opus 5.6 | 定视觉标准，独立审生图提示词与实际图片，区分硬伤和审美偏好 |

**用户决定最终审美。** 同一项由不同助手制作和主审，最多三版、两轮模型审核。通过即停。第三轮扣积分前先拿到用户对本次内容和金额的确认，第三版只交用户终审。欧阳系列技能用于提供检查标准。

**人物图和场景图直接送独立多图参考。** 保留文字分镜，不生成分镜图、关键帧、独立道具图或拼板。每段实际可用的结尾决定下一段如何开始。M7 在创作、交接和付款前逐项复核，任一维度低于 7.5 分就退回。

[三方如何交接及纠偏](manhua-director/references/collaboration.md) · [单项审核与付费前检查](manhua-director/references/production.md)

**[主入口](manhua-director/SKILL.md) · [编剧与调度](manhua-director/references/story.md) · [多图动画](manhua-director/references/production.md) · [精剪与高清交付](manhua-director/references/post.md) · [阶段和独审](manhua-director/references/checkpoints.md)**

## 使用

在能访问本地素材和工具的 Codex 会话中提供原页文件夹，例如

> 用 $manhua-director 把这个文件夹里的漫画改成一分钟左右的韩漫动画。韩语对白，中文字幕，本地曲库配乐，按约定预算执行，交付 1080P 无水印成片和净版。

> 用 $manhua-director 接着上次进度做。先查回执，已成功的镜头不要重做。

> 只做剧本、逐镜时长和资产清单，先不生成。

默认 Seedream 5.5 以 1K 出资产，可灵 4.5 用 16:9、480P 独立多图参考。480P 审核通过后，ChatCut 从剪辑工程输出 1920×1080。放大输出受原素材细节限制。实际付费由所选模型、时长和账户决定。

## 安装与本机依赖

把所需目录完整复制到 `$CODEX_HOME/skills/`。独立协作只需 `studio-collab`。完整漫改制作需将同一版本的 `manhua-director` 和 `studio-collab` 放在该目录下并列安装。未设置 CODEX_HOME 时使用 `~/.codex/skills/`。保留原有安装的备份。打开新会话后以 `$manhua-director` 调用。适用 Python 3.10+，最终解码复核需 PyAV。另需已登录的 Updream CLI、ChatCut Desktop 工具连接、独立审核能力及本地授权曲库。

### 连接三个助手

1. Codex 是操作入口。示例指令为「用 $manhua-director 让 Gemini 写一个面馆场景的生图提示词，Claude 桌面版审核。只交文字，先别生成。」无需给三边各发一次指令。
2. 按 [Agent Cast 安装说明](https://github.com/KKKKhazix/khazix-skills/tree/main/agent-cast) 配置已登录的反重力 CLI 和 antigravity 成员。把 [四个场景模板](manhua-director/references/cast-scenes) 复制到 `~/.config/agent-cast/scenes/`。自定义 AGENT_CAST_CONFIG 时放在配置文件旁的 scenes 目录。同名文件先比较再合并，保留原配置。运行 `python -B "已安装路径/cast.py" show --me codex` 核对场景和成员。若装在其他目录，用 MANHUA_CAST 指定 cast.py 的绝对路径。
3. 登录 Claude 桌面版普通聊天，允许 Codex 使用本机 computer-use 交接必要的文字或图片。此路径独立于 Agent Cast，不调用 Claude Code。若入口或型号不可用，保留待审核状态，其他工作可以继续。

具体操作见[文字派单及轮次记录](manhua-director/references/collaboration.md)。模型名是默认选择，实际可用性由本机账号和工具决定。仓库只含调度方法、模板与代码，第三方工具、素材、模型及对应授权由使用者配置。

**费用与数据**　doctor、pack、collect、参数预检及默认 release 不提交生成。handoff.py cast 和兼容别名 dispatch 会传递简报并可能占用模型额度。release.py 加 --execute 才会请求生成。先核预估费用、授权和实时画布。脚本不能代替本人授权或证明实际审核人身份。离线测试使用模拟接口。

升级后同步四个场景模板。新任务使用第 3 版交接格式，在制作与开审时传入 --rules，交稿及模型判断时提供 --proof。旧工程保留历史回执和时间线。新请求须核对并补录可证实的本集轮次、交付编号、提示词版本和媒体轮次。旧版 ouyang 审核记录作历史参考，不能改名充当新的签审。证据不足暂停该项，勿重发成功任务。

```shell
python -B manhua-director/scripts/routes.py route jury
python -B -m unittest discover -s tests
```

### 导演分镜扩展

第 05 步调用独立安装的 [story-to-screen](https://github.com/milkjor/story-to-screen)。有剧本时按模式 B 设计镜头，已有分镜时直接校验并给逐镜意见。再由 RH TV、欧阳同学与可灵复核拍法和参考图。该依赖注明仅限个人学习，请遵循原项目使用条件。本仓库仅提供连接方式。

将完整的 `story-to-screen` 目录放到下述技能根目录，确认 `story-to-screen/SKILL.md` 与 `story-to-screen/scripts/av_check.py` 均在。若 Codex 校验器不接受顶层 `version`，将版本号移入本机副本的 `metadata`。校验命令中的 63 用实际目标秒数替换。

```shell
python -B manhua-director/scripts/routes.py route shots
python -B manhua-director/scripts/routes.py av-check script "剧本校验稿.md"
python -B manhua-director/scripts/routes.py av-check shotlist "逐镜表.md" --target 63 --tolerance 2
```

### 技能发现

默认查找 `$CODEX_HOME/skills` 和 `~/.agents/skills`。其他来源在 `$CODEX_HOME/manhua-director.local.json` 指定路径。下面为占位示例，换成本机真实文件。RH TV 既支持 SKILL.md，也支持包含主入口及 references 的 ZIP。

```json
{
  "paths": {
    "novel-humanize": "<小说写作目录>/novel-humanize/SKILL.md",
    "shuorenhua": "<小说写作目录>/shuorenhua/skills/shuorenhua/SKILL.md",
    "C1": "<规范目录>/AI剧长篇剧本创作要求.docx",
    "rhtv-director-spec": "<规范目录>/rhtv-director-spec.zip",
    "short-drama-finishing": "<精剪目录>/short-drama-finishing/SKILL.md",
    "BGM": "<授权本地曲库目录>"
  }
}
```

在仓库根目录运行以下检查，按输出补齐可灵、欧阳同学、ChatCut 等本机入口。repair 组按故障选用。`--live` 只读查询模型档位。请将本机路径、凭据、原图、任务回执、私有媒体与制作工程留在仓库外。

```shell
python -B manhua-director/scripts/routes.py doctor
python -B manhua-director/scripts/routes.py doctor --live
python -B manhua-director/scripts/routes.py route story
```
