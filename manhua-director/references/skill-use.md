# 制作和审核用同一版 Skill

同一个镜头，制作人要能说清自己怎样执行规则，主审要能独立指出实际成品是否符合规则。两人持有同版总导演、对应环节的子 Skill 和适用附属规范。审稿时隐藏作者的自评，不能隐藏共同依据。即使只做一次改稿、审图、局部补拍或盲审也照办。

## 先确定范围

`S` 为安装目录，`JOB` 为本集某项某一版的单独目录。一个固定编号可对应几个不同环节。SEG03 的 video-prompt 和 video 用两个目录，各有自己的轮次。默认模型和独审人按[分工表](collaboration.md)，除非用户明确更改，不能自动换模型。先确认界面、会话和实际输入能力。

| 交付项 | 制作与审核共同读取 | 重点附属资料 |
|---|---|---|
| brief、story | story 路由。欧阳总控、叙事导演、novel-humanize、shuorenhua、C1 | 本技能编剧章节。创意提案与完整剧本分别编号 |
| shot | shots 路由。story-to-screen、欧阳预演、RH TV、可灵多图与提示词 | 模式 B、视听语言、分镜方法、模板、自检子流程、RH TV 导演层和技术层 |
| look、image-prompt、image | assets 路由。RH TV、欧阳预演与画面质检 | 导演层和技术层、角色和空间基准。图像须看实际原图 |
| video-prompt、video | shoot 路由。可灵多图、提示词、片头检查、欧阳导演与画面质检 | 生成章节与具体动作、图序、视频修改范围和接点 |
| audio-prompt、audio、edit | cut 路由。ChatCut 短片、音频、精剪、欧阳质检 | 项目、同步、复看，声音另查对白与音效。曲库是本地素材，不外传 |
| export | review 路由及声音和剪辑规范 | 复看、同步、交付，核真实文件和音轨 |

每项同时读取本总纲、[三方协作](../../studio-collab/SKILL.md)、对应章节、检查表、欧阳总控、M7 及其模板。以上是最低范围。按 `routes.py route 阶段名` 和[总纲](../SKILL.md)继续读任务实际触发的规范。需要审片时读 jury，遇返修读 repair，适用的附加条款也交给双方。例如涉及调色，初始化时加 `--extra chatcut-color-grading`。涉及字幕，加 `--extra short-drama-finishing:references/captions.md`。可重复传入。外部工具的使用方式仍由导演根据实际权限决定。

先读本阶段专业 Skill 并提取适用标准，再按[图文规则](visual-review.md)准备授权材料。只有用户明确指定具体对象才增加对标，不能因有图或提到风格类别而自动找图。需图像时使用 --visual 并核对逐图证据。Claude 按[最小授权](../../studio-collab/references/privacy.md)直读本机原文，核对 read_receipts。缺回执不得仅靠附件或模型记忆制作、签审。

## 开工前准备

以下由 Codex 操作。不要请用户逐项录入。先用 `routes.py doctor` 定位本机依赖。缺失时核对本机路径、已有安装和用户指定的可信来源，在授权范围内补齐。涉及私有资料或无权访问时标记缺项，停在受影响的步骤。不能下载同名未知替代品、编造条款或凭模型印象继续。

```shell
python -B "S/scripts/skill_rules.py" init "JOB" SEG03 video-prompt 1
python -B "S/scripts/skill_rules.py" read manhua-director
python -B "S/scripts/skill_rules.py" read kling-v45-preview-prompt
python -B "S/scripts/skill_rules.py" read ouyang-anti-inertia-breaker:references/anti-inertia-templates.md
```

按 `rules.json` 的 clauses 逐项读原文，以上只示范三个入口。每项 quote 填与本稿相关、可分享的连续原文，至少六个字符。要能说明怎么做、怎么判断，不能用标题或路径凑数。若有多条要求，保留覆盖必要要求的原段落，额外的章节用 --extra 添加。脚本按本机实际文件校验原文与版本。授权不足时在本地处理可处理的部分，不把整库、私有文件、凭据或作者自评交给其他服务。

```shell
python -B "S/scripts/skill_rules.py" prepare "JOB"
```

得到制作和独审各自的交接材料。两份材料都含同一组原文、出处及 skill_id。第三版只生成制作材料，附依据交用户判断。规则或依据有变时禁止覆盖已发出的材料。先追溯原版本，未开工的可另建目录，已开工的不能重置次数。

## 一项一版怎么走完

1. **开工**　执行 [film_gate.py 的示例](collaboration.md#文字派单示例)。make 带 `--rules "JOB/rules.json"`。Codex 自己制作也要先读 maker-skills.md，按条款执行。Gemini 的文字交接由 handoff.py pack 自动把制作条款装入 request.md。只有核实实际授权和收件人后才能 cast。派给 Claude 用普通桌面聊天，附上对应材料。
2. **交付**　制作人逐条注明结果在何处、采取了什么处理。文字交稿时 `deliver` 带 `--proof "JOB/reply.json"`。其他交付用 `--proof "JOB/make-use.json"`。实际渲染前让制作人按该媒体项的规则确定参数和检查标准，按[两个目录的交接方法](production.md#两个目录如何交接)分别归档。收回实物再附上真实结果与制作记录，提示词通过不代表实物通过。
3. **独审**　review 带原样的 `--rules "JOB/rules.json"`。主审独立读 reviewer-skills.md 和授权材料。给 Claude 普通聊天、Gemini 盲审及其他不共享目录的入口附上该文件正文，不能只报路径。不得转发作者的 applied、修订解释或自评。首遍盲审规则保留，但不透露剧情答案。完成后逐项指出证据和结论，记录在 review-use.json。遇到证据不足用 unknown，不能先给通过。
4. **通过或退回**　模型给出的 pass、revise 要带 `--proof "JOB/review-use.json"`。制作与主审分别按交接材料末尾的 JSON 填 skill_id、model 和 applied。逐项写明实际镜号、行句、图中位置、时码或参数和对应判断。比如制作记录写“03 镜人物向画右走，门在右侧”，主审应对照原格和候选稿检查左右关系、审片时给出对应时码。只写“已读”“符合”或复制制作方记录不能放行。
5. **修订与停手**　第一轮只退阻断项。第二轮仍各自加载对应规则，核对变化和连带影响。第三轮收费先让用户确认该项和报价。第三版仍按 Skill 制作，人审无需填写模型证明，绝不加开一次模型审核。纯审美取舍归用户。

两边都要核实实际模型和执行过程。程序能核对来源、版本、分工、记录和完整性，无法证明某个模型真正理解条款，不能替代导演对照原件验收。旧版回稿可以查阅，缺少对应规则的历史审核不能伪造或用于新付费提交。作品和本地规则记录保存在工程内，不上传到代码仓库。
