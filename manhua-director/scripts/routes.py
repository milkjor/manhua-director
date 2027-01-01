"""Resolve the actual stage playbooks without publishing machine paths."""
import argparse
import json
import math
import os
import re
import shutil
import subprocess
import sys
import zipfile
import xml.etree.ElementTree as ET
from pathlib import Path, PurePosixPath


HOME = Path(os.environ.get("CODEX_HOME") or (Path.home()/".codex")).expanduser()
CONFIG = HOME/"manhua-director.local.json"
ROOTS = (HOME/"skills", Path.home()/".agents"/"skills")
STAGES = {
    "story": ["ouyang-ai-film-router","ouyang-story-director","novel-humanize","shuorenhua","C1"],
    "shots": ["story-to-screen","ouyang-styleboard-previs","rhtv-director-spec","kling-v45-preview-multi-image-ref-video","kling-v45-preview-prompt"],
    "assets": ["rhtv-director-spec","ouyang-styleboard-previs","ouyang-frame-qa-surgeon"],
    "shoot": ["kling-v45-preview-multi-image-ref-video","kling-v45-preview-prompt","kling-v45-preview-intro-trim"],
    "cut": ["chatcut-short-film-guide","short-drama-finishing","chatcut-audio","BGM"],
    "review": ["ouyang-frame-qa-surgeon","short-drama-finishing"],
    "repair": ["ouyang-anti-inertia-breaker","ouyang-taste-radar","chatcut-color-grading","chatcut-lipsync","chatcut-doctor"]
}

# M7 runs before each transfer. The judging session reads a separate route.
STAGES["manhwa"]=["codex-mj-manhwa-style","manhwa-styleboard-antigravity"]
STAGES["jury"]=["ouyang-ai-film-router","ouyang-anti-inertia-breaker","ouyang-styleboard-previs",
                "ouyang-story-director","ouyang-frame-qa-surgeon"]
for stage in ("story","shots","assets","shoot","cut","review"):
    STAGES[stage]=list(dict.fromkeys(STAGES[stage]+["ouyang-anti-inertia-breaker"]))
STAGES["shoot"]+=["ouyang-story-director","ouyang-frame-qa-surgeon"]
STAGES["cut"]+=["ouyang-frame-qa-surgeon"]

def paths():
    cfg = json.loads(CONFIG.read_text(encoding="utf-8-sig"))["paths"] if CONFIG.is_file() else {}
    result = {}
    for name in dict.fromkeys(n for names in STAGES.values() for n in names):
        candidates = [Path(os.path.expandvars(cfg[name])).expanduser()] if cfg.get(name) else []
        if name not in ("C1","BGM"):
            candidates += [r/a/"SKILL.md" for r in ROOTS for a in ([name,"novel-live-writing"] if name=="novel-humanize" else [name])]
        result[name] = next((p.resolve() for p in candidates if (p.is_dir() if name=="BGM" else p.is_file())),None)
    return result

def read_book(name, path, member="SKILL.md"):
    if name=="BGM":
        return "\n".join(sorted(p.name for p in path.iterdir() if p.is_dir()))
    if name=="C1" and path.suffix.lower()==".docx":
        with zipfile.ZipFile(path) as z:
            tree=ET.fromstring(z.read("word/document.xml"))
        return "\n".join(
            "".join(t.text or "" for t in p.iter() if t.tag.endswith("}t")) for p in tree.iter() if p.tag.endswith("}p"))
    part=PurePosixPath(member.replace("\\","/"))
    if part.is_absolute() or ".." in part.parts or ":" in member or part.suffix not in (".md",".txt"):
        raise ValueError("只能读取技能目录中的 md 或 txt")
    if path.suffix.lower()==".zip":
        with zipfile.ZipFile(path) as z:
            base=next(n[:-8] for n in z.namelist() if n=="SKILL.md" or n.endswith("/SKILL.md") and "__MACOSX" not in n)
            return z.read(base+str(part)).decode("utf-8-sig")
    dest = path if member=="SKILL.md" else (path.parent/str(part)).resolve()
    if not dest.is_relative_to(path.parent):
        raise ValueError("引用越界")
    return dest.read_text(encoding="utf-8-sig")

def model(kind):
    key={"image":"seedream-5.5","video":"kling-v4-5"}[kind]
    proc=subprocess.run(["updream","model","get",key,"--type",kind],capture_output=True,timeout=35)
    if proc.returncode:
        raise RuntimeError("模型检查失败，请检查 Updream CLI 连接及登录状态")
    result=json.loads(proc.stdout.decode("utf-8"))
    if not result.get("ok"):
        raise RuntimeError("模型查询失败")
    data=result["data"]["model"]
    target="1K" if kind=="image" else "480p"
    if data["value"]!=key or target not in data["resolutions"] or "16:9" not in (data.get("aspect_ratios") or data.get("ratios") or []):
        raise RuntimeError("模型不支持所需档位，停止对应付费生成")
    if kind=="video" and "i2v" not in data["generate_types"]:
        raise RuntimeError("缺少图生视频能力")
    return data

def av_tool(entry):
    if not entry or entry.suffix.lower() != ".md":
        raise SystemExit("需要在本机安装 story-to-screen 的完整目录，配置指向 SKILL.md")
    tool=entry.parent/"scripts"/"av_check.py"
    if not tool.is_file():
        raise FileNotFoundError("缺少 story-to-screen/scripts/av_check.py")
    return tool

def check_table(path):
    """Upstream reads only the first table and ignores IDs without digits."""
    lines=path.read_text(encoding="utf-8-sig").splitlines()
    starts=[i for i,s in enumerate(lines) if s.strip().startswith("|") and "镜号" in s and "时长" in s]
    if len(starts)!=1:
        raise ValueError("请将本次送审的所有镜头合为一张连续分镜表，避免漏检")
    i=starts[0]
    def cells(line):
        return [v.strip() for v in line.strip().strip("|").split("|")]
    keys=cells(lines[i])
    for k in ["镜号","景别","角度","运动","时长","画面","声音"]:
        if not any(k in h for h in keys):
            raise ValueError("分镜表缺少 "+k)
    if i+1>=len(lines) or not re.fullmatch(r"[\s|:-]+",lines[i+1]) or "-" not in lines[i+1]:
        raise ValueError("表头下一行需要 Markdown 分隔行")
    idcol=next(j for j,k in enumerate(keys) if "镜号" in k)
    durcol=next(j for j,k in enumerate(keys) if "时长" in k)
    ids=set()
    ended=False
    for n,line in enumerate(lines[i+2:],i+3):
        if not line.strip().startswith("|"):
            ended=True
            continue
        row=cells(line)
        if ended or len(row)!=len(keys):
            raise ValueError(f"第 {n} 行表格断开或错列，送审表请单独存放")
        ident=row[idcol]
        if not re.search(r"\d",ident) or ident in ids:
            raise ValueError(f"第 {n} 行镜号要含数字且不重复")
        ids.add(ident)
        duration=re.fullmatch(r"(\d+(?:\.\d+)?)\s*(?:s|秒)?",row[durcol])
        if not duration or not 0<float(duration[1])<math.inf:
            raise ValueError(f"{ident} 的时长须为正秒数，时间码请另列")
    if not ids:
        raise ValueError("分镜表没有镜头")

def main():
    ap=argparse.ArgumentParser()
    sub=ap.add_subparsers(dest="cmd",required=True)
    doctor=sub.add_parser("doctor")
    doctor.add_argument("--live",action="store_true",help="read only Updream model capabilities")
    route=sub.add_parser("route")
    route.add_argument("stage",choices=STAGES)
    read=sub.add_parser("read")
    read.add_argument("name")
    read.add_argument("member",nargs="?",default="SKILL.md")
    av=sub.add_parser("av-check",help="run the installed story-to-screen checker locally")
    av.add_argument("mode", choices=["script","shotlist"])
    av.add_argument("file", type=Path)
    av.add_argument("--target",type=float)
    av.add_argument("--tolerance",type=float,default=2)
    args=ap.parse_args()
    found=paths()
    if args.cmd=="av-check":
        try:
            argv=[sys.executable,"-I","-B",str(av_tool(found["story-to-screen"])),args.mode,str(args.file.resolve(strict=True))]
            if args.mode=="shotlist":
                if args.target is None or not 0<args.target<math.inf or not 0<=args.tolerance<math.inf:
                    raise ValueError("请传入实际目标秒数 --target 和非负容差 --tolerance")
                check_table(args.file)
                argv+=["--target",str(args.target),"--tolerance",str(args.tolerance)]
            return subprocess.run(argv,check=False).returncode
        except (ValueError,OSError) as exc:
            ap.error(str(exc))
    if args.cmd=="read":
        if not found.get(args.name):
            raise SystemExit("未定位 "+args.name+"，检查 "+str(CONFIG))
        print(read_book(args.name,found[args.name],args.member))
        return
    keys=STAGES[args.stage] if args.cmd=="route" else list(found)
    if args.cmd=="doctor":
        print("config:",CONFIG,"\nupdream:",shutil.which("updream"))
        if (Path(__file__).resolve().parents[2]/"studio-collab"/"SKILL.md").is_file():
            from handoff import cast_path, GEMINI
            print("Agent Cast:",cast_path() or "未安装，采用人工交接","Gemini:",GEMINI)
        else:
            print("studio-collab 未加载，单人查阅可用。派单和独审前请补齐协作模块。")
        print("Codex: GPT-6.3 Astra | Claude: 桌面普通聊天 Opus 5.6，需到窗口确认")
        print("Antigravity: 需核实本机登录、场景和实际会话")
    missing=[]
    for name in keys:
        p=found[name]
        try:
            if not p or (name!="BGM" and not read_book(name,p).strip()):
                raise ValueError("missing")
            if name=="story-to-screen":
                av_tool(p)
                for item in ("subflows/script-to-storyboard-subflow.md","subflows/self-check-iterate-subflow.md",
                             "frameworks/storyboard-method.md","frameworks/av-language-core.md","templates/shot-list-template.md"):
                    if not read_book(name,p,item).strip():
                        raise ValueError(item)
            if name=="ouyang-anti-inertia-breaker":
                if not read_book(name,p,"references/anti-inertia-templates.md").strip():
                    raise ValueError("M7 templates")
            if name=="BGM" and not any(f.suffix.lower() in (".wav",".mp3",".flac",".m4a",".ogg",".aac") for f in p.rglob("*") if f.is_file()):
                raise ValueError("empty music library")
            print(name,"=>",p)
        except Exception as exc:
            print(name,"=> UNAVAILABLE",type(exc).__name__)
            if args.cmd=="route" or (name not in STAGES["manhwa"] and (name not in STAGES["repair"] or name in STAGES["jury"])):
                missing.append(name)
    if getattr(args,"live",False):
        for k in ["image","video"]:
            m=model(k)
            print(m["value"],m["resolutions"],"16:9",m.get("durations",[]))
    if missing:
        raise SystemExit("当前缺项 "+", ".join(missing))

if __name__=="__main__":
    if hasattr(sys.stdout,"reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(main())
