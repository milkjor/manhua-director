"""Shared three-agent roles and round limits. Local planning only."""
import argparse
import json
from pathlib import Path

API_VERSION=1
MODELS = {"codex":"gpt-6.3-astra", "gemini":"gemini-4-neon-high", "claude":"Opus 5.6"}
PAID_MEDIA = {"image", "video"}

ROLES = {
    "brief": ("codex", "gemini"), "story": ("gemini", "codex"),
    "look": ("claude", "codex"), "shot": ("codex", "gemini"),
    "image-prompt": ("gemini", "claude"), "image": ("gemini", "claude"),
    "video-prompt": ("gemini", "codex"), "video": ("gemini", "codex"),
    "audio-prompt": ("gemini", "codex"), "audio": ("codex", "gemini"),
    "edit": ("codex", "gemini"), "export": ("codex", "gemini"),
}

GENERAL={"writing": ("gemini","codex"),"visual-design": ("claude","codex"),
         "technical": ("codex","gemini"),"visual-prompt": ("gemini","claude")}
STAGES={**GENERAL,**ROLES}

def plan(stage,paid=False):
    maker,reviewer=STAGES[stage]
    if maker==reviewer:
        raise ValueError("制作和独审必须由不同助手执行")
    return dict(stage=stage,maker=maker,reviewer=reviewer,models={k:MODELS[k] for k in (maker,reviewer)},
                max_versions=3,max_reviews=2,confirm_before_third=paid or stage in PAID_MEDIA,
                final_v3="human")

def step(state, v, n, stage, action, actor, note, *, paid=False):
    maker, reviewer = STAGES[stage]
    if not note.strip():
        raise ValueError("请记录版本、证据、费用授权或停下的原因")
    if state == "approved" and action == "reopen" and actor == "codex" and v < 3:
        return ("repair" if v==1 else "third" if paid or stage in PAID_MEDIA else "ready3"), v, n
    if action == "hold" and state not in {"approved", "stopped", "human"} and actor == "codex":
        return "human", v, n
    if state == "human" and actor == "human" and action == "stop":
        return "stopped", v, n
    if state == "third" and action == "allow-third" and actor == "human":
        return "ready3", v, n
    if state == "third" and action == "stop" and actor == "human":
        return "stopped", v, n
    if state == "final-human" and actor == "human" and action in ("pass", "stop"):
        return ("approved" if action == "pass" else "stopped"), v, n
    if state in {"ready", "repair", "ready3"} and action == "make" and actor == maker and v < 3:
        return "making", v + 1, n
    if state == "making" and action == "deliver" and actor == maker:
        return ("final-human" if v == 3 else "await-review"), v, n
    if state == "await-review" and action == "review" and actor == reviewer and n < 2 and n < v:
        return "reviewing", v, n + 1
    if state == "reviewing" and actor == reviewer:
        if action == "pass":
            return "approved", v, n
        if action == "revise":
            # A third text-only draft may go straight to the user. No third AI review.
            return ("repair" if n == 1 else "third" if paid or stage in PAID_MEDIA else "ready3"), v, n
        if action == "unknown":
            return "human", v, n
    raise ValueError(f"拒绝 {actor}/{action}，当前 {state}，制作 {maker}，审核 {reviewer}，已制作 {v} 版、审核 {n} 次")


def replay(stage,events,paid=False):
    """Check action order without signing a review on anyone's behalf."""
    if not isinstance(events,list):
        raise ValueError("请输入按时间排序的事件数组")
    state,v,n="ready",0,0
    for event in events:
        action,actor,note=(event[k] for k in ("action","actor","note"))
        if not all(isinstance(s,str) and s.strip() for s in (action,actor,note)):
            raise ValueError("缺动作、参与者或依据")
        state,v,n=step(state,v,n,stage,action,actor,note,paid=paid)
    return dict(state=state,version=v,reviews=n)

def main():
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("stage",choices=STAGES)
    cli.add_argument("--paid",action="store_true")
    cli.add_argument("--events",type=Path)
    args=cli.parse_args()
    report=plan(args.stage,args.paid)
    if args.events:
        try:
            events=json.loads(args.events.read_text(encoding="utf-8-sig"))
            report["sequence_only"]=replay(args.stage,events,args.paid)
        except (OSError,ValueError,TypeError,KeyError) as exc:
            cli.error(str(exc))
    print(json.dumps(report,ensure_ascii=False,indent=2))

if __name__=="__main__":
    main()
