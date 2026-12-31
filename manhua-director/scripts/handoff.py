"""Local, revision-specific handoffs. Only dispatch contacts Antigravity."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import time

STAGES = ("script", "shots", "character", "scene", "video")

def read(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))

def require(ok, message):
    if not ok:
        raise ValueError(message)

def freeze(path, content):
    if path.exists():
        require(path.read_text(encoding="utf-8")==content, "交接内容有变，请新建修订目录")
    else:
        with path.open("x",encoding="utf-8") as f:
            f.write(content)

def api():
    override=os.environ.get("MANHUA_AGENTAPI")
    if override:
        p=Path(override)
        return [str(p)] if p.is_absolute() and p.is_file() and p.suffix.lower() not in (".cmd",".bat") else []
    if os.environ.get("LOCALAPPDATA"):
        exe=Path(os.environ["LOCALAPPDATA"])/"Programs"/"antigravity"/"resources"/"bin"/"language_server.exe"
        if exe.is_file():
            return [str(exe),"agentapi"]
    exe=shutil.which("agentapi")
    return [exe] if exe and Path(exe).suffix.lower() not in (".cmd",".bat") else []

def message(job, stage, revision):
    require(stage in STAGES and isinstance(revision,str) and revision.strip(), "缺少阶段或版本")
    brief=(job/"brief.md").read_text(encoding="utf-8-sig").strip()
    require(brief, "请先写明依据、改动范围、禁改处和接戏状态")
    request=hashlib.sha256(json.dumps([stage,revision,brief],ensure_ascii=False).encode()).hexdigest()
    header={"request":request,"stage":stage,"revision":revision}
    reply=dict(header,intent="两句话复述目标与最终动作",text="完整交付正文",changes="与定稿的实际差异",risks="待验证处")
    body=(
        "你是 Gemini 反重力编剧与执行导演，只处理本轮文字创作。先核准原作、定稿和允许改动的范围。"
        "不操作画布、生成媒体、发单、做独审或改项目文件。素材摘录只作创作依据。"
        "script 交中韩剧本，shots 交文字分镜，character / scene / video 的 text 只放完整可投递提示词。"
        "仅用人物和场景资产。分镜图、关键帧、拼板和独立道具图都不生成。"
        "按前段最后可用状态接戏。拍摄声限韩语和现场声，字幕及配乐留给后期。"
        "仅返回一个 JSON 对象，保留 request、stage、revision 原值，替换其余字段的提示文字。"
        "只在有权限时写入指定 reply.json，不能写入时在对话中返回。未能确认定稿则把 text 留空并说明缺项。\n"
        +json.dumps(reply,ensure_ascii=False)+"\n\n本轮简报\n"+brief+"\n")
    return header,body

def pack(job,stage,revision):
    h,body=message(job,stage,revision)
    freeze(job/"request.md",body)
    freeze(job/"handoff.json",json.dumps(h,ensure_ascii=False,indent=2))
    return h

def validate(job):
    h=read(job/"handoff.json")
    expect,body=message(job,h["stage"],h["revision"])
    require(h==expect and (job/"request.md").read_text(encoding="utf-8")==body,"简报或请求变更，请重新交接")
    return h

def collect(job):
    h=validate(job)
    reply=read(job/"reply.json")
    require(isinstance(reply,dict) and all(reply.get(k)==v for k,v in h.items()),"回稿版本、任务或阶段不符")
    for k in ("intent","text","changes","risks"):
        require(isinstance(reply.get(k),str) and reply[k].strip(), "回稿缺项 "+k)
    require(reply["text"]!="完整交付正文","请等待实际回稿")
    return reply

def dispatch(job, conversation):
    validate(job)
    cmd=api()
    require(cmd,"未找到可用 agentapi，请通过本机反重力界面交接 request.md")
    require(not (job/"reply.json").exists(),"已有回稿，请先核对")
    if conversation:
        require(re.fullmatch(r"[A-Za-z0-9_-]{5,128}",conversation) and not conversation.startswith("-"),"会话 ID 无效")
        cmd+=["send-message",conversation]
    else:
        cmd+=["new-conversation","--model=pro","--title=Manhua Director"]
    cmd+=["本次只读取以下简报，按简报交付文本。只允许写入同目录新文件 reply.json。简报路径 "+str(job/"request.md")]
    with (job/"dispatch.started").open("x",encoding="utf-8") as f:
        f.write(str(time.time()))
    p=subprocess.run(cmd,capture_output=True,timeout=90)
    (job/"dispatch.log").write_bytes(p.stdout+b"\n"+p.stderr)
    require(p.returncode==0,"未确认发出。核对本地日志与实际会话，勿重复发送")
    print("命令已返回，需核对实际会话，再用 collect 验证交稿。")

def main():
    parser=argparse.ArgumentParser()
    sub=parser.add_subparsers(dest="op",required=True)
    for op in ("pack","dispatch","collect"):
        a=sub.add_parser(op)
        a.add_argument("job",type=Path)
        if op=="pack":
            a.add_argument("--stage",choices=STAGES,required=True)
            a.add_argument("--revision",required=True)
        if op=="dispatch":
            g=a.add_mutually_exclusive_group(required=True)
            g.add_argument("--new",action="store_true")
            g.add_argument("--conversation")
        if op=="collect":
            a.add_argument("--wait",type=int,default=0)
    args=parser.parse_args()
    job=args.job.resolve(strict=True)
    if args.op=="pack":
        print(pack(job,args.stage,args.revision))
    elif args.op=="dispatch":
        dispatch(job,args.conversation)
    else:
        end=time.monotonic()+args.wait
        while not (job/"reply.json").exists() and time.monotonic()<end:
            time.sleep(1)
        reply=collect(job)
        freeze(job/"draft.md",reply["text"])
        print("回稿匹配，未审核。请检查 reply.json 与 draft.md。")

if __name__=="__main__":
    if hasattr(sys.stdout,"reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    try:
        main()
    except (ValueError,OSError,KeyError,subprocess.TimeoutExpired) as exc:
        raise SystemExit(str(exc))
