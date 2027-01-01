"""Local handoffs. Only the explicit cast and dispatch operations contact Antigravity."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import sqlite3
from film_gate import reserve_draft
import skill_rules as skills
import subprocess
import sys
import time

STAGES = ("script", "shots", "character", "scene", "video", "audio")
GEMINI = skills.MODELS["gemini"]

def cast_path():
    custom = os.environ.get("MANHUA_CAST")
    roots = [Path.home()/".agents", Path(os.environ.get("CODEX_HOME") or Path.home()/".codex")]
    choices = [Path(custom).expanduser()] if custom else [r/"skills"/"agent-cast"/"cast.py" for r in roots]
    return next((p.resolve() for p in choices if p.is_absolute() and p.is_file()), None)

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

def message(job, stage, revision, version=3):
    require(stage in STAGES and isinstance(revision,str) and revision.strip(), "缺少阶段或版本")
    brief=(job/"brief.md").read_text(encoding="utf-8-sig").strip()
    require(brief, "请先写明依据、改动范围、禁改处和接戏状态")
    request=hashlib.sha256(json.dumps([stage,revision,brief],ensure_ascii=False).encode()).hexdigest()
    header={"request":request,"stage":stage,"revision":revision}
    require(type(version) is int and version in (1,2,3),"未知交接格式")
    if version>=2:
        header["contract"]=version
    if version==3:
        require(stage in skills.DRAFT,"分镜须由 Codex 编写，使用 reviewer-skills.md 交 Gemini 复查")
        packet=read(job/"rules.json")
        skills.vis.verify_job(job,packet)
        name,sep,num=revision.upper().rpartition("-V")
        require(sep and name and num in ("1","2","3"),"版本须为固定编号-v轮次")
        header["skill_id"]=skills.verify(packet,name,skills.DRAFT[stage],int(num))
        header["model"]=GEMINI
    reply=dict(header,intent="两句话复述目标与最终动作",text="完整交付正文",changes="与定稿的实际差异",risks="待验证处")
    instructions=""
    if version==3:
        reply.update(skills.proof_template(packet,"gemini"))
        directions=skills.directions(packet,"gemini",schema=False)
        instructions="\n"+directions+"\n仅返回下方一个 JSON。保留 model 和 skill_id，逐项填写 applied，不把证据塞进 text。\n"
    body=(
        ("你是 Gemini 反重力编剧和生成提示词作者。只处理本轮文字任务，核准定稿与允许改动范围。"
         if version>=2 else "你是 Gemini 反重力编剧与执行导演，只处理本轮文字创作。先核准原作、定稿和允许改动的范围。")+
        "不操作画布、生成媒体、发单、做独审或改项目文件。素材摘录只作创作依据。"
        + ("script 交中韩剧本，shots 只给导演文字分镜的可行性意见，character / scene / video / audio 的 text 只放完整可投递提示词。"
           if version>=2 else "script 交中韩剧本，shots 交文字分镜，character / scene / video 的 text 只放完整可投递提示词。")+
        "仅用人物和场景资产。分镜图、关键帧、拼板和独立道具图都不生成。"
        "按前段最后可用状态接戏。拍摄声限韩语和现场声，字幕及配乐留给后期。"
        + ("仅返回一个 JSON 对象，保留 request、stage、revision、contract 原值，替换其余字段的提示文字。"
           if version>=2 else "仅返回一个 JSON 对象，保留 request、stage、revision 原值，替换其余字段的提示文字。")+
        "只在有权限时写入指定 reply.json，不能写入时在对话中返回。未能确认定稿则把 text 留空并说明缺项。\n"
        +instructions+json.dumps(reply,ensure_ascii=False)+"\n\n本轮简报\n"+brief+"\n")
    return header,body

def pack(job,stage,revision):
    h,body=message(job,stage,revision)
    freeze(job/"request.md",body)
    freeze(job/"handoff.json",json.dumps(h,ensure_ascii=False,indent=2))
    return h

def validate(job):
    h=read(job/"handoff.json")
    expect,body=message(job,h["stage"],h["revision"],h.get("contract",1))
    require(h==expect and (job/"request.md").read_text(encoding="utf-8")==body,"简报或请求变更，请重新交接")
    return h

def check_reply(h,reply):
    require(isinstance(reply,dict) and all(reply.get(k)==v for k,v in h.items()),"回稿版本、任务或阶段不符")
    for k in ("intent","text","changes","risks"):
        require(isinstance(reply.get(k),str) and reply[k].strip(), "回稿缺项 "+k)
    require(reply["text"]!="完整交付正文","请等待实际回稿")
    if h.get("contract")==3:
        # Check the coverage against the local packet in collect and cast.
        require(isinstance(reply.get("applied"),dict) and reply["applied"],"回稿缺少 Skill 执行证据")
    return reply

def verify_usage(job,h,reply):
    if h.get("contract")==3:
        packet=read(job/"rules.json")
        skills.evidence(reply,"gemini",h["skill_id"],packet["clauses"],packet.get("visual"))
    return reply

def collect(job):
    h=validate(job)
    return verify_usage(job,h,check_reply(h,read(job/"reply.json")))

def decode_cast(raw,header):
    """Agent Cast prints the actual answer first and appends its own instructions."""
    text=raw.lstrip()
    if text.startswith("```"):
        text=text.partition("\n")[2].lstrip()
    reply,_=json.JSONDecoder().raw_decode(text)
    return check_reply(header,reply)

def cast(job,item,conversation=None):
    header=validate(job)
    require(header.get("contract")==3,"旧稿只供核对，派单须按本版 Skill 重新准备")
    bridge=cast_path()
    require(bridge,"找不到 Agent Cast，配置 MANHUA_CAST 指向已安装的 cast.py")
    require(not (job/"reply.json").exists(),"已收到回稿，不重发")
    require(header["stage"]!="shots","分镜由 Codex 制作，独立审核请用新会话，不沿用编剧会话")
    args=[sys.executable,"-B",str(bridge),"run","film-draft",str(job),str(job/"request.md"),
          "--me","codex","--to","antigravity","--model",GEMINI]
    if conversation:
        session=conversation.removeprefix("antigravity:")
        require(re.fullmatch(r"[A-Za-z0-9_][A-Za-z0-9_-]{4,127}",session),"会话标识无效")
        args+=["--resume","antigravity:"+session]
    require(not any((job/name).exists() for name in ("dispatch.started","dispatch.log")),"有投递记录，先查原会话")
    reserve_draft(job,item,header)
    with (job/"dispatch.started").open("x",encoding="utf-8") as f:
        f.write(str(time.time()))
    proc=subprocess.run(args,capture_output=True,env=dict(os.environ,PYTHONUTF8="1"))
    answer=proc.stdout.decode("utf-8-sig",errors="replace")
    match=re.search(r"\[会话 ID：(antigravity:[A-Za-z0-9_-]{5,128})\]\s*\Z",answer)
    with (job/"dispatch.log").open("x",encoding="utf-8") as f:
        json.dump({"returncode":proc.returncode,"session":match[1] if match else None},f)
    require(proc.returncode==0,"投递或只读检查未通过，请查 dispatch.log，勿自动重发")
    require(header==validate(job),"发出后简报已变化，停止接收")
    reply=verify_usage(job,header,decode_cast(answer,header))
    with (job/"reply.json").open("x",encoding="utf-8") as f:
        json.dump(reply,f,ensure_ascii=False,indent=2)
    print("已收 Gemini 文本，续聊标识见 dispatch.log。请 collect 后另交独立审核。")

def main():
    parser=argparse.ArgumentParser()
    sub=parser.add_subparsers(dest="op",required=True)
    for op in ("pack","dispatch","cast","collect"):
        a=sub.add_parser(op)
        a.add_argument("job",type=Path)
        if op=="pack":
            a.add_argument("--stage",choices=STAGES,required=True)
            a.add_argument("--revision",required=True)
        if op in ("dispatch","cast"):
            a.add_argument("--item",required=True)
            g=a.add_mutually_exclusive_group(required=True)
            g.add_argument("--new",action="store_true")
            g.add_argument("--conversation")
        if op=="collect":
            a.add_argument("--wait",type=int,default=0)
    args=parser.parse_args()
    job=args.job.resolve(strict=True)
    if args.op=="pack":
        print(pack(job,args.stage,args.revision))
    elif args.op in ("cast","dispatch"):
        cast(job,args.item,args.conversation)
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
    except (ValueError,OSError,KeyError,sqlite3.Error,subprocess.TimeoutExpired) as exc:
        raise SystemExit(str(exc))
