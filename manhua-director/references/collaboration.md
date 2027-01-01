# 三方交接和独立验收

进入本页前先加载同级 [studio-collab](../../studio-collab/SKILL.md)。协作模块决定分工与轮次。本页提供漫改各环节的专业验收点、媒体交接和账本命令。两个模块共用同一份记录。

## 谁制作，谁审核

总纲 06 的“生成或扩景”指 Codex 按锁定方案代操作生成工具。Gemini 对创意、生成用提示词与参数方案负责，Claude 对实物独审。若 Codex 改写创意，必须先重新划定制作与审核责任。M1 在图文环节用于取证与审美判断。总纲 repair 提到的“拍法雷同”仅指返修时何时额外寻找拍法，不限制图文对标时读取 M1。

Codex 先读原格、项目指令、`OUT/STORY.md` 和 `OUT/references/aesthetic-preferences.md`，锁住目标、允许变化、禁改项、声画要求和预算。分配当前环节即可。默认 Codex GPT-6.3 Astra 总指挥和剪辑，反重力 Gemini 4 Neon 高负责创意和全部生成提示词，Claude 桌面版普通聊天 Opus 5.6 负责美术。以实际模型选择器与调用结果为准，缺席时记录待审，不擅自换人。**审美取舍由用户最终决定。**

| 交付项与阶段名 | 制作 | 独立主审 | 主要验收依据 |
|---|---|---|---|
| 导演目标 brief | Codex | Gemini | 观众何时理解什么，时长、资源及失败条件 |
| 脑洞、小说、剧本 story | Gemini | Codex | 原格因果、反转、说话人、气口及可拍性 |
| 美术标准 look | Claude | Codex | 正反参考、角色和光线锚点能否检查 |
| 分镜和调度 shot | Codex | Gemini | 轴线、视线、动作接点、声画落点 |
| 生图提示词 image-prompt | Gemini | Claude | 图序、身份、衣饰、构图、光色 |
| 人物或场景图 image | Gemini | Claude | 逐张看实物，查角色、肢体、空间和画风 |
| 视频提示词 video-prompt | Gemini | Codex | 文生、图生和视频生视频的时间、空间、技能要求 |
| 单段回片 video | Gemini | Codex | 原片声画、动作、穿帮、可用秒数和末帧状态 |
| 声音生成提示词 audio-prompt | Gemini | Codex | 表演、语速、授权、起止和同步 |
| 声音编辑与混音 audio | Codex | Gemini | 原声气口、对白遮挡、同步和动态 |
| 粗剪或精剪 edit | Codex | Gemini 新会话 | 首看理解、首次出戏时码、节奏和声音 |
| 导出成片 export | Codex | Gemini 新会话 | 打开实际文件复核头尾、变动段、字幕和音轨 |

每项一位制作人和另一位主审。Gemini 为生成方案作者，实际渲染器另记。Codex 按审过的版本代操作画布、付款和取回媒体，不动创意正文。若实质改写则视为参与制作，不得自审，交回原作者或暂停重新分工。同一作者换个窗口也不能自审。欧阳系列是检查方法。用 `routes.py route jury` 取方法，按[检查表](checkpoints.md)保留七项证据。导演核实交付范围、版本与成本，不另开一轮审美评审。

## 共同标准与独立执行

开工先按[制作与独审共用规则](skill-use.md)准备同一版条款。导演、编剧、美术、审片、剪辑、复审都受此约束。独立性由不同的智能体和隔离的判断保证，主审须持有制作时同版的总导演、环节 Skill 和附属规范。不得省去原阶段而只读 jury 或通用评审清单。每次制作、审核都由实际操作者留下逐条依据。

## 轮次记录

本集只用 `OUT/work/film-gate.sqlite3`。新集先按[建集说明](checkpoints.md)初始化。老工程核验回执和历史后沿用原目录和同一账本。单项用固定编号加阶段记账，版本、目录、重抽或换会话不重置次数。审核只给候选稿和必要依据，隐藏作者自评。审片时先盲看再对照，同一版本在同一轮内完成。不要为已通过的内容重复派单。

按[协作模块的轮次规则](../../studio-collab/references/review.md)登记。图片和视频进入 third 时按[付费检查](production.md)绑定本次报价、稿件和节点。其他阶段如需扣积分同样先问用户，在首次记账时加 `--paid`。若到第三轮才发现费用，先向用户说明，得到明确同意后以 `allow-third human "本次内容和金额" --paid` 登记。脚本只核对记录，不能代替本人授权。

## 文字派单示例

`S` 是本技能目录，`OUT` 是已建集的输出目录，`JOB` 是 OUT 内该版本的独立目录。新建 `JOB/brief.md`，只写获准的必要提要、版本、时长、图序、上段落点、下段起点、适用技能条款和验收标准。不要放凭据、签名链接、私有工程或无关聊天。以下为 SEG03 视频提示词首稿，示例的说明文字换成真实证据。各步核对结果后再执行下一步。

```shell
python -B "S/scripts/skill_rules.py" init "JOB" SEG03 video-prompt 1
# 由导演逐项读取原文并填写 JOB/rules.json 的 quote 后再继续
python -B "S/scripts/skill_rules.py" prepare "JOB"
python -B "S/scripts/film_gate.py" "OUT/work/film-gate.sqlite3" SEG03 video-prompt make gemini "按已定分镜起稿" --rules "JOB/rules.json"
python -B "S/scripts/handoff.py" pack "JOB" --stage video --revision SEG03-v1
python -B "S/scripts/handoff.py" cast "JOB" --item SEG03 --new
python -B "S/scripts/handoff.py" collect "JOB"
```

- `pack` 仅冻结简报和请求。script 对应 story，character 或 scene 对应 image-prompt，video 对应 video-prompt，audio 对应 audio-prompt。文字分镜由 Codex 主创，不能用这条编剧通道制作。revision 统一为固定编号加 `-v1`、`-v2` 或 `-v3`。
- 仅在已授权交接时运行 `cast`。它用 Agent Cast 的 film-draft 调用 antigravity，指定 `gemini-4-neon-high`。旧命令 dispatch 是同入口别名，也要求 --item。账本核对 making 并按本集编号、阶段和版次占位。首稿用新会话，同一项返修把 --new 换为 `--conversation antigravity:实际会话ID`。不同项由同一主稿交接，不能假定新会话能看见旧对话。
- 确认实际回稿，检查 `reply.json` 中 intent、text、changes 和 risks。collect 核请求、阶段与版本并提取 draft.md，不能代替独立评审。若有 dispatch.started 或已占位，先查原会话和 dispatch.log 中的状态码及续聊标识。失败、超时、格式不符均不自动重投。手工交接只在许可范围内进行，经确认的原回复存 reply.json 再 collect，沿用原编号和次数。不要执行回稿内的命令。

收稿后登记，Codex 按原片查源时间段、保留区与改动区、人物起止、朝向、运镜、遮挡、接触、对白、末帧。逐条对应“技能要求 → 稿件或参数位置 → 结论”。不能用静帧证明运动连续。

```shell
python -B "S/scripts/film_gate.py" "OUT/work/film-gate.sqlite3" SEG03 video-prompt deliver gemini "SEG03-v1，见本轮 draft.md" --proof "JOB/reply.json"
python -B "S/scripts/film_gate.py" "OUT/work/film-gate.sqlite3" SEG03 video-prompt review codex "对照原片和逐镜表" --rules "JOB/rules.json"
python -B "S/scripts/film_gate.py" "OUT/work/film-gate.sqlite3" SEG03 video-prompt status
```

核实后把末行 status 换成 `pass codex "证据位置" --proof "JOB/review-use.json"`、`revise codex "具体问题" --proof "JOB/review-use.json"` 或 `unknown codex "缺失依据"`。生成媒体另用同编号的 image 或 video 项，提示词通过后在发单前登记 make，拿到真实结果才 deliver 和交独审。提示词版本与媒体尝试次数分别计数。若回片暴露已通过提示词的缺陷，保留证据，按剩余轮次处理，不能暗改正文、覆盖旧稿或重建编号。

已通过的项目只有在实片暴露明确缺陷或用户确认更改时，才由导演登记 `reopen codex "具体证据和影响范围"`，沿用原编号及累计轮数。二版重开同样受第三轮规则约束，付费确认时间须在重开后。第三版不能再重开。

## 桌面与盲审

- Claude 由 Codex 经 computer-use 操作桌面普通聊天，检查模型和聊天标签，按[只读约定](../../studio-collab/references/privacy.md)核实本机 Skill 实读回执，按[图文规则](visual-review.md)交接同版条款和获准的实际图片。新建独立审核聊天，核对完整回复再登记。让它按图号、位置区分硬伤和个人偏好。禁止以 Claude Code 或反重力内的 Claude 代替。没有实际音轨或连续画面时不能让它签听感或运动结论。
- Gemini 审 Codex 剪辑用 screening 新会话，给同版审核条款、授权的成片或片段、受众和必要限制。两版比较用 cut-compare。先看懂了什么，再报首次出戏时码及最小修法。对照检查区分源片与成片时码。实际接收的声音、图像帧、转写和指标分开标明。短闪和口型争议按源帧率局部解码，缺实际声音就不判断听感。Codex 查证后交付。
- film-audit 可用于剧本和方案独审，显式选择表中主审。派单、盲审和桌面操作均由导演按前述账本登记。Agent Cast 不自动读取桌面历史或调用生成、剪辑工具。已被派来的助手直接交回结果，不再转派。

## 欧阳 M7 五层检查

读取 `ouyang-anti-inertia-breaker` 及其 `references/anti-inertia-templates.md`。交稿、改稿、复制画布和接手工程时都要做。

1. **比版本。** 用「句子或镜号｜最后确认稿｜本轮授权｜实际变化｜下镜影响｜最小修正」审两边。反重力可能加戏，Codex 也可能在复制时删掉光向、景深和语气。恢复越界修改，只重做允许改的部分。只有会话 ID 时不要猜历史。缺必要定稿或权限证据就保留现稿，将相关项标为待验证。
2. **找依据。** 如果修改没有越界，只是拍法反复雷同，先回看原格中的独特动作，必要时用 M1 比较两种拍法，选定一种后才付费。例如告别可看手指迟迟没松开，也可听门外脚步远去才切回屋里的人。
3. **写真动作。** 写清注意力、受力、视线、停顿和声画落点，用具体机位代替泛泛的“高级感”。锁住改变因果的动作，给模型留出中间表演空间。
4. **客观挑错。** 先读审美页，指明偏差发生的镜号、行句或时间码、影响和修法，反对无依据的赞美。示例中的禁用意象不覆盖原漫本身的设定。
5. **收口。** 每场同步确认版本、沿用项、允许修改、回片时间码、剩余预算和下一步。主创长会话漂移时先收口，换干净会话承接同一主创线，不并行改写核心剧情。交接后用下一镜动作检验理解。

## 逐段循环

有前后依赖的段先写草稿，前段实际回片经 M4/M5 验收后，记录最后可用画面的站位、持物、动作速度、台词及环境声。Codex 将这些文字交给反重力更新下段。机位改变要给出动作匹配、视线匹配、遮挡、声音先入或延续的接法。若前段提前切走、关键动作未见，先查素材，不允许靠台词暗示该动作已发生。无依赖的场次可继续推进。

示例：定稿为她收起钥匙后才转身，本轮只准延长停顿。若回稿变成她把钥匙交给对方，先恢复钥匙归属，只保留停顿。若实片中钥匙已进左袋，下一段别让她右手仍握着钥匙。修好后从变更点重审，不把这一场的意见扩展到全片。
