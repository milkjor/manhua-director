"""Resolve the actual stage playbooks without publishing machine paths."""
import argparse
import json
import os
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
    "shots": ["ouyang-styleboard-previs","rhtv-director-spec","kling-v45-preview-multi-image-ref-video","kling-v45-preview-prompt"],
    "assets": ["rhtv-director-spec","ouyang-frame-qa-surgeon"],
    "shoot": ["kling-v45-preview-multi-image-ref-video","kling-v45-preview-prompt","kling-v45-preview-intro-trim"],
    "cut": ["chatcut-short-film-guide","short-drama-finishing","chatcut-audio","BGM"],
    "review": ["ouyang-frame-qa-surgeon","short-drama-finishing"],
    "repair": ["ouyang-anti-inertia-breaker","ouyang-taste-radar","chatcut-color-grading","chatcut-lipsync","chatcut-doctor"]
}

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
    args=ap.parse_args()
    found=paths()
    if args.cmd=="read":
        if not found.get(args.name):
            raise SystemExit("未定位 "+args.name+"，检查 "+str(CONFIG))
        print(read_book(args.name,found[args.name],args.member))
        return
    keys=STAGES[args.stage] if args.cmd=="route" else list(found)
    if args.cmd=="doctor":
        print("config:",CONFIG,"\nupdream:",shutil.which("updream"))
    missing=[]
    for name in keys:
        p=found[name]
        try:
            if not p or (name!="BGM" and not read_book(name,p).strip()):
                raise ValueError("missing")
            if name=="BGM" and not any(f.suffix.lower() in (".wav",".mp3",".flac",".m4a",".ogg",".aac") for f in p.rglob("*") if f.is_file()):
                raise ValueError("empty music library")
            print(name,"=>",p)
        except Exception as exc:
            print(name,"=> UNAVAILABLE",type(exc).__name__)
            if name not in STAGES["repair"]:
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
    main()
