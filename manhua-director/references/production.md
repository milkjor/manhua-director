# 06–09 人物与场景多图直出

每次制作和审核先读[共同规则](skill-use.md)。提示词与实际出图、回片分开建项，各自准备 rules.json。提交前的 JOB 对应已审提示词与本次生成参数。同编号下的 image 或 video 在单独目录生成自己的条款单，执行 make 时指定它。生成后按该项检查真实结果并另交主审，不能把提示词证据当成实物证据。

### 两个目录如何交接

以 SEG03 的第一版视频提示词、第二次实拍为例。

| 目录 | 账本阶段和版本 | 操作 |
|---|---|---|
| JOB（例如 SEG03/prompt-v1-take2） | video-prompt 第 1 版 | 沿用该版已核实的 rules.json、交接原件和回稿。生成计划和节点预检使用这个目录。不能复制历史发单标记来重新执行 |
| MEDIA（例如 SEG03/video-v2） | video 第 2 版 | 单独用 skill_rules.py init "MEDIA" SEG03 video 2 并 prepare。把这份制作条款和批准的生成方案交 Gemini，只让它按规则确认可执行参数、参考图职责和验收点。Codex 按原文操作，不交给 Gemini 付款 |

媒体制作记录用 Gemini 按 MEDIA 条款实际交回的 make-use.json，不能套用提示词的 applied。Codex 取回实物后用 deliver 登记真实文件和制作证据。图片交 Claude 普通聊天，视频由 Codex 主审。审核时使用 MEDIA 的 reviewer-skills.md，不提供制作者自评。同理，图片的 image-prompt 和 image 也分开。实物若在开工后取得，先按[图文交接](visual-review.md)在 MEDIA 追加 candidate，再用该目录的证据交付与审核。handoff.py pack 只处理剧本和提示词。媒体参数交接通过 film-draft 的单独文字简报完成，返修沿用原轮次，不因分目录重置。

## 1. 资产与文字调度

按[图文审核](visual-review.md)区分美术参考、模型生成输入和实际候审图。锁定来源与版本，明确哪张图仅供比较。不要把对标原画自动送进生成工具。

先读 [三方协作](collaboration.md) 和 [审核顺序](checkpoints.md)。`route assets` 后读取 RH TV、欧阳 M2 与画面质检。复用授权原格和旧资产。新图只有人物或场景两种。需要反打时补场景空间，物件和手的关系写入角色或场景提示词。Codex 负责原格整理、横屏扩景、布局与生成，反重力写提示词。明确骨相、衣饰侧别、光向、相对高度和横向补景。先独审文字与成本，再逐张看实际图，未过的图不能做视频输入。

`route shoot` 后读可灵多图、提示词、片头技能和欧阳 M3。使用 Updream 的多张独立参考图。只借鉴官方 Skill 的参考职责、动作与片头检查方法，跳过会拼板或启用首帧的提交脚本。原格用于读戏和资产依据。视频引用经核验的人物图和场景图，分镜以文字保留。不得把姿态分镜、关键帧、单独道具图或上一段截图改名后当资产。复杂动作先改变文字调度、减轻单段负荷或改切点。

反重力按四段交回生成正文，Codex 在送审前核全文和图序。

1. 概要。时长、原作视觉风格、本段情绪变化及最终动作。
2. 绑定。按输入顺序逐张说明负责人物身份、衣着或空间。沿用当前 Updream 通道实际支持的图号表达，不照搬其他 API 字段。
3. 声画。写说话人、韩语台词、音色、气口、听者反应和现场声。保留纯净画面，原片无字幕、气泡、BGM 或水印。音乐和字幕留在后期表。
4. 连续表演。上段实际状态、发起动作、接触受力、对方反应、运镜方向、最后动作和剪接余量。核心构图精确控制，过程以动作因果为主。别逐秒强塞切镜。检查接触点、手脚、道具换手和走位。

## 2. 画布和只读预检

使用前看 `updream project --help` 及当前 model get。确认账号空间与项目 ID。使用既有凭据，不把密钥写进脚本、参数或记录。若通道要求团队等额外参数而脚本未支持，先解决适配，不切换到其他账号。查 `canvas inspect --full --project PROJECT`。按场次分行，原格依据在左、人物与场景居中、视频输出在右。按输入图总高度估行距，避免重叠和跨行。复用已有图可建引用节点，不重复收费。只上传当前获准使用的必要素材。对同一批可逐项审、合批整理，每项单独记录。

每项单独用一个 JOB 修订目录，先收齐 rules.json、brief.md、request.md、handoff.json、reply.json，再由 Codex 写 plan.json。下例仅示结构，prompt 必须逐字取自实际 reply.json 的 text。author 为实际主创会话标识。图序与 roles 逐项对应，节点 ID 均为字符串。

```json
{"project":"12345","item":"SEG03","attempt":2,"prompt_version":2,"revision":"SEG03-v2","author":"创作会话标识","kind":"video","seconds":5,"refs":["301","302"],"roles":["character","scene"],"previous":null,"entry":"独立开场，手在门把上","exit":"人走出门，门还在回弹","prompt":"实际反重力回稿全文"}
```

- 图片任务 kind 为 image，purpose 只能为 character 或 scene，与交接阶段一致，不填 seconds，refs 至少有一张源图。图片采用 seedream-5.5、1K、16:9、单图。视频采用 kling-v4-5、i2v、16:9、480p、独立 ref_images，至少两张且不超过当前上限。禁止混用首尾帧。模型可用参数现场核对。
- previous 为 null 仅限真正的首段或独立场，Codex 主审核实原因。有依赖时 previous 填上段实片验收文件的相对路径，另写 previous_revision 和 previous_state，分别对应其 revision 和 out_state。上段实物和接点改变后，先让反重力重核起势再审。不得为提前提交而取消依赖。
- 运行 `python -B "S/scripts/updream_plan.py" "JOB/plan.json"`，只读模型和画布，在本地保存 config.json、params.json、fingerprint.json。摘要涵盖计划、参数、回稿、上游验收。原文、图序或落点变化另建修订目录。
- Codex 按当前帮助创建输出节点。`updream node create --type KIND --model MODEL --prompt PROMPT --node-config-json JOB/config.json --x X --y Y --width 768 --height 432 --ratio 16:9 --project PROJECT`。用参数数组传实值，避免 shell 更改换行或引号。依次 `updream connection add --from INPUT --to OUTPUT --project PROJECT`。检查每条边为参考边。
- 运行 `python -B "S/scripts/updream_plan.py" "JOB/plan.json" --check OUTPUT`，保存实际节点、指纹与模型到 checked.json。本步骤不发单，还需独审和生成授权。

## 3. 两份独立记录

**指定主审**核实画布、实物、相邻镜头、预算、可拍性和授权修改后，在 JOB 写 review.json。七项按检查表顺序填写真实分数、证据和时间码。若审核者无写权限，由 Codex 原样保存其回复并附原始来源，不得代打分。下面示例故意不可放行。

```json
{"scope":"preflight","panel":"codex","reviewer":"独立审核会话标识","decision":"pending","skill_id":"提示词规则编号","model":"gpt-6.3-astra","applied":{},"revision":"SEG03-v2","node":"实际输出节点","digest":"checked.json 的 digest","scores":[],"evidence":[],"m7":"本次差异、接点及修订记录","continuity_checked":false}
```

review.json 的 skill_id、model、applied 以及适用的 images 和 Claude 的 read_receipts 从该提示词版的真实独审记录逐项带入，不能留空。可以直接将本文件作为 pass 的 --proof。上段回片 take.json 另写固定编号 item，使用上段 video 版次本身的 skill_id、model、applied，和其实际验收记录一致。第三版由用户终审时保留本项 skill_id 和人工结论，免填模型与 applied。发布前按本集账本比对，不以七项评分代替 Skill 证据。

生图提示词由 Claude 桌面版审核，panel 填 claude。视频提示词由 Codex 审核，panel 填 codex。第三版文字已交用户终审时填 human，需保留用户结论和对应七项真实核验记录，禁止代签。旧版 ouyang 记录只作为历史资料。

同一批可以共用一个未参与制作的独立审核会话。每项分别留会话标识、指纹、七条 evidence 和七个 scores，不能用总评替代。通过后 decision 为 pass，continuity_checked 才能为 true。每次回片另写 take.json，沿用 panel、reviewer、decision、scores、evidence 字段并按实物重新评分，按实际素材轮次填 attempt，前两次视频由 codex 审核，第三次由 human 终审。添加 scope 为 take、author、revision、viewed、timecode 和 out_state。完整实看听后 viewed 才能为 true，timecode 给出源片可用区间，out_state 为最后可用动作、人物与声画状态。证据不足和仅有抽样时不能填已验证。

**Codex**核对已获授权的范围、剩余预算、实时报价、图序、上游实物及历史。每个 JOB 写 execution.json。cost 为本项预计积分，remaining 为扣除已花和冻结后的本次可用授权额度。纯价格变化重新核预算。无明确数字上限时以本次获准方案实际估价和余额中较低值约束，不能拿余额冒充授权。单一执行者串行核账。

```json
{"node":"同一输出节点","digest":"同一指纹","authorized":false,"basis":"本轮授权范围和出处","history_clear":false,"inputs_checked":false,"cost":null,"remaining":null}
```

三项布尔值须逐一核实，缺任一项不执行。脚本核对记录和实时画布，无法替人判断原图内容、授权真伪或审核身份。独审结论不能放宽用户预算。

## 4. 最终检查和单项提交

JOB 固定在本集 OUT 下。先核对 OUT/episode.json 和 [本集轮次账本](collaboration.md)。plan.json 里的 item 为固定编号，prompt_version 对应已通过的 image-prompt 或 video-prompt 版本，attempt 为本次 image 或 video 制作轮次。两者各为 1–3 的整数，不能由目录名猜测。执行前媒体项须为 making。历史工程先对账，在已有工程里补录可验证的事件；证据不足停下，不可假设这是首次制作。

任一轮次为 3 且会扣积分，报价明确后先询问用户。只有收到对该次操作的明确同意，才在 execution.json 中另记 third_credit_approval，包含 approved 为 true、by 为 human、与本次一致的 node、digest、数字 cost，以及 basis（确认原意与出处）和 confirmed_at（含时区的 ISO 8601 时间，不得早于相关二审退回或晚于当前时刻）。内容、节点或费用有变须重新确认。总预算、审美认可、旧回执都不能替代。脚本只能核记录，不能替用户同意。


```text
python -B "S/scripts/release.py" "JOB"
```

先运行上面的只读检查。只在当前确实需要制作且已获授权、独立审查和工程复核都通过时，由 Codex 在该命令末尾加 `--execute`，付费提交这一项。不得绕开此入口直接发单。脚本重读实际画布并核余额，按固定编号和轮次占用唯一提交位置，再独占写 submitted.json，沿用单项幂等键并保留 receipt.json。检查真实冻结额和返回状态。任何异常先查原节点、回执和预算，不删除标记、不自动重试。按 `updream task get TASK_ID --project PROJECT` 追原任务到终态。失败先查原因和解冻，重试、补拍、付费修复均受同一轮次和授权限制。不要并发重复投同一段。

## 5. 到片验收

先检查现有素材，难动作优先选择能进正片的短段验证。每段正式回片和替换片由 Codex 按欧阳 M4/M5 实速核对声画，检查片头最初 7–12 帧，疑似残影继续找到首个纯净帧。原始声画入点分别记录，不能固定裁半秒。查变脸、手脚、口型、音色、衣饰、动作与声画同步。保存原片和 take.json。未获可用落点，暂停依赖段。已有相邻片则试接动作与反应，必要时试声音先入或延续。先用现有动态素材修复，确实缺失剧情动作才提最短补拍方案。
