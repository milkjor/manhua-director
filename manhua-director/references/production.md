# 06–09 资产、画布与可灵动画

## 画面准备

按 `route assets` 读取 RH TV 和 ouyang-frame-qa-surgeon。优先选清晰的原作脸、原格姿态及已有合格场景。列表标出复用与缺口。对话构图、换手、拥抱、身体接触、上下车、换驾驶位等空间不清时先补关键帧，检查左右方向、手指、受力点、脚位、衣饰、视线和背景。可复用的图不要重生。画面不出现文字、气泡、漫画拟声和格线。只使用有权使用的源素材，不裁除平台要求保留的标识。

用 RH TV 写每张图的提示词，给出漫画风格锁定、人物特征、左右站位、景别和镜头高度、光源、动作落点、向两边延展的环境、要排除的错误。付费前独审提示，生成后看原图。禁止把未审核的生成图当作下段已确认的脸。

## 从提示词到真实任务

按 `route shoot` 读取可灵的多图、提示词、片头三个技能。借用构图和动作约束。若其他脚本会拼成单张首帧、改变费率或切平台，保留 Updream CLI 的独立多图路径。提示词按顺序指明每张图的职责，不能把合成拼板当作多图。用当前通道确认过的图号语法。以场景内实际发生的有先后顺序的动作描述视频。

```text
参考 1 管人物脸与衣着，参考 2 管对手，参考 3 管空间，参考 4 管动作起势
画风与构图 / 镜头方向 / 角色重心、视线与接触点
起势 → 主动作 → 被动反应 → 落点和剪接余量
说话人 + 韩语原句 + 语气节奏 + 对方闭口反应 + 现场声
无字幕、气泡、配乐、署名、拟声字、拼板与漫画格线
```

不要把可灵的音频参考支持与实际输出有无人声混为一谈。实际回片检查音轨和韩语，缺声或错声再做配音方案，避免为一行对白重拍整段。

### 上画布与预检

1. 通过 `updream project --help` 确认本项目，使用明确的 `--project`，团队项目核实工作区。`updream model get seedream-5.5 --type image` 与 `updream model get kling-v4-5 --type video` 按需核实字段、图数、档位、时长。用 CLI 既有凭据，不把密钥写入命令、配置或记录。不显示签名 URL。先读真实帮助和示例，接口变化时按当前能力校正。
2. `updream canvas inspect --full --project PROJECT` 检查已有任务和坐标。按场次分行，原格 → 人物、场景和道具 → 关键帧 → 视频输出。上游在左、下游在右。按本行最高节点或参考图总高度加间隔推算下一行。复用图片可用已有结果再建只读引用节点，不重复生成。核实 `asset upload --help` 后只上传必要图，`node create --type image --cover-url ...` 放置参考。生成前审核画布与提示词。
3. 每个图或视频任务一个独立修订目录。创建 plan.json，项目和节点 ID 为字符串。参考数组按提示词图序填已核准的真实图像节点 ID。图片任务 kind 为 image，省略 seconds。例子只示范结构。
   
```json
{"project":"12345","kind":"video","seconds":5,"refs":["301","302","303"],"prompt":"参考1定男主脸，参考2定女主，参考3定门廊。她疾步追上，他缩肩格挡，衣袖回弹后两人停住对视。脚步和衣料声，无字幕、气泡或音乐。"}
```

4. `python -B "S/scripts/updream_plan.py" "JOB/plan.json"` 只读模型与画布，生成本地 config.json、params.json 和指纹。图像固定 seedream-5.5、1K、16:9、单图、reference_images。动画固定 kling-v4-5、i2v、16:9、480p、ref_images 多图。不得混入首尾帧。指纹或图序改变要重审。
5. 从 plan 传入完整原提示词创建输出节点，`updream node create --type KIND --model MODEL --prompt PROMPT --node-config-json JOB/config.json --x X --y Y --width 768 --height 432 --ratio 16:9 --project PROJECT`。依次 `updream connection add --from INPUT --to OUTPUT --project PROJECT`。确认所有边 is_reference。再运行 `python -B "S/scripts/updream_plan.py" "JOB/plan.json" --check OUTPUT`，核对实际设置、任务、引用、位置，保存 checked.json 和复用的 key.txt。这个脚本绝不发单。
6. 对指纹一致的候审件独立审核。复核模型价格、参考图数限制、总预算、已花、冻结、重试额度和余额，不硬编码旧价。检查同项目历史是否已有相同结果、进行中或失败待退款的任务。每个修订只允许一个提交者。
7. 已获生成授权且审核通过时，由总导演直接执行以下命令。先把项目、指纹、费用和幂等键写入本地 submitted.json。KEY 取 key.txt 原值。立即保存完整回执为 receipt.json，敏感地址不进入用户报告。

```text
updream node generate OUTPUT --kind KIND --model MODEL --params-json JOB/params.json --idempotency-key KEY --project PROJECT
updream task get TASK_ID --project PROJECT
```

8. 按原任务号等终态并核实落到画布的实际结果。超时先查画布、回执和冻结，未决时不重发。同请求在确认确需重试时沿用原键。失败先归因并核对费用，修正后另开修订并重审。相同问题再次发生时暂停该类任务，先处理其他镜头。预算外补拍另行确认。

## 到片验收

使用正式回传的可用素材。保留原始文件和实际时码。先拍一段最难且可入片的表演，通过后再拍同类动作。逐段实速看听，逐帧看开头 7–12 帧，疑似拼板残影时检查到首个纯净全屏帧。分别标记画面入点和可用原声，不固定裁掉半秒。核角色变脸、动作断裂、手脚、服装、口型、人物音色和漏词。保留每个片段的可用帧区间 [入帧, 出帧) 和问题时码。先调剪点、换实拍反应、局部修正，缺少关键动作才最小范围补拍。
