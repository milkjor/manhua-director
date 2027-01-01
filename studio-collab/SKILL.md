---
name: studio-collab
description: 三方协作。用户要求 Codex 分派任务、反重力 Gemini 制作、Claude 桌面版核图、独立复核、多人接力或限制返工成本时使用。可以单独调用，也可以由专业 Skill 按需加载。日常单人问答不触发外发。
---

# 三方协作

Codex 接收一个明确的交付项，选择一位制作人和另一位主审，再把结果交回调用方。只用本次需要的人。先锁定编号、目标、材料、不能改的部分、预算和验收依据。用户指定的范围优先。收到下级任务或已设置 AGENT_CAST_ACTIVE 时直接完成本单，不继续转派。

## 只加载当前步骤

| 现在要做的事 | 读取和执行 |
|---|---|
| 只排分工或估轮次 | 本页和 `scripts/coordination.py` 即可，停在计划，不发单 |
| 要交给其他助手 | 读[派单与交接](references/dispatch.md)，核实实际入口和模型，给最少必要资料 |
| 需要 Claude 本机读取或公开发布 | 先读[权限和公开检查](references/privacy.md)，缺授权暂停该项 |
| 收稿、独审、复审或计费 | 读[独审与轮次](references/review.md)，核实当前版本，写回原项目 |
| 上游已有专业流程 | 沿用其账本、总 Skill、对应子 Skill、附属规范及证据要求。只回传本次结果，不再次启动上游 |

默认 Codex GPT-6.3 Astra 统筹、执行工具和剪辑。反重力 Gemini 4 Neon 高写创意与生成提示词。Claude 桌面普通聊天 Opus 5.6 制作美术标准、独审静态视觉。每次制作和独审按同一版专业 Skill 逐项执行，分别留下证据。同一作者不能另开窗口自审。模型、能力或材料未核实则注明缺口，不私自替换。最多三次制作、两次模型审核，第三轮要花积分先问用户，第三版与审美取舍交用户。

## 独立入口

`C` 指本技能目录。Python 3.10+，标准库即可。按实际项目选择 `writing`、`technical`、`visual-design` 或 `visual-prompt`，支持专业流程的阶段名。命令只在本机给出分工和流程检查结果。

```shell
python -B "C/scripts/coordination.py" writing
python -B "C/scripts/coordination.py" image-prompt --paid
```

交回编号和版本、实际制作人及主审、已执行的规范、证据位置、结论、剩余轮次和待人工事项。只有已收到的结果才能登记。独立运行无需安装影视项目、模型或媒体生成工具。实际跨应用交接须具备对应入口。
