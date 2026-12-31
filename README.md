# 漫改总导演 · manhua-director

给 Codex 一集漫画，按原作写戏、调度多图动画、独立审片并无水印交付。也支持只审剧本、只做资产、局部返修和断点续做。

## 三方工作流

| 角色 | 分工 |
|---|---|
| Codex 总导演、总剪辑 | 读原作，维护 STORY.md，操作 Updream 画布、扩图和连线，复核积分、提交任务、ChatCut 后期与交付 |
| Gemini 反重力编剧、执行导演 | 在一条主创会话中写剧本、文字分镜、人物与场景提示词、连续视频提示词，按实片交接状态修订 |
| 欧阳独立评委 | 用欧阳系列技能在未参与制作的会话独立审查，付费前逐项看版本，回片后逐段试接，成片另开盲审 |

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

将仓库内的 `manhua-director` 子目录完整复制到 `$CODEX_HOME/skills/`。未设置 CODEX_HOME 时使用 `~/.codex/skills/`。保留原有安装的备份。打开新会话后以 `$manhua-director` 调用。适用 Python 3.10+，最终解码复核需 PyAV。另需已登录的 Updream CLI、ChatCut Desktop 工具连接、独立审核能力及本地授权曲库。

本仓库提供调度规则和辅助脚本，第三方 Skill、漫画、创作资料、音视频和账号由使用者在本机配置。请按各自授权使用。反重力需要已登录的客户端及适用的 agentapi，接口不可用时可以文件交接。检测到程序不表示已能发送。实际运行仍需 Codex、Gemini、独立审核任务和剪辑工具协作。

**费用与数据**　doctor、pack、collect、参数预检和默认 release 不提交生成。handoff.py dispatch 会向反重力投递本机简报路径，可能使用模型额度。仅在获得对应授权后使用。release.py 与 --execute 同用会提交单项付费生成，先核实独审、预算和实时画布。审核与授权记录由执行方核实，脚本不鉴别人员身份。自动化测试使用虚拟素材与模拟接口，不发单。

旧工程可沿用既有目录、回执和时间线。新提交项在独立修订目录完成交接和独审，不重复生成历史成功任务。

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
