"""Deterministic input order, episode checkpoints, and release evidence."""
import argparse
import sqlite3
import json
import re
import sys
from datetime import datetime,timezone
from pathlib import Path
from uuid import uuid4

STEPS = ["原漫索引","剧情分析","中韩剧本","剧本审核","文字分镜","人物与场景","画布与预算",
         "动画生成","原片验收","剪辑工程","声音与字幕","480P盲审","1080P成片","交付与复核"]
GATES = {2,4,5,6,7,9,10,12,14}
CHECKPOINTS={2:"story",4:"story",5:"shot",6:"image",7:"video-prompt",9:"video",
             10:"edit",11:"audio",12:"edit",14:"export"}
EXTS = {".jpg",".jpeg",".webp",".png",".gif",".tif",".tiff",".bmp",".avif",".pdf"}

def check(test,message):
    if not test:
        raise ValueError(message)

def natural(path):
    return [int(t) if t.isdigit() else t.casefold() for t in re.split(r"(\d+)",str(path))]

def inventory(folder):
    files=[f for f in folder.rglob("*") if f.is_file() and f.suffix.lower() in EXTS and not any(
        p.startswith(".") or p=="__MACOSX" for p in f.relative_to(folder).parts)]
    check(files,"目录中没有图像或 PDF")
    return [[f.relative_to(folder).as_posix(),f.stat().st_size,f.stat().st_mtime_ns]
            for f in sorted(files,key=lambda f:(natural(f.relative_to(folder)),str(f)))]

def save(path,data):
    tmp=path.with_name(str(uuid4())+".tmp")
    tmp.write_text(json.dumps(data,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    tmp.replace(path)

def show(state):
    i=state["next"]
    print("输入文件",len(state["inputs"]),"下一步",i,STEPS[i-1] if i<=14 else "已交付")
    if state["history"]:
        print(json.dumps(state["history"][-1],ensure_ascii=False))

def run(a):
    root=a.root.resolve()
    path=root/"episode.json"
    if a.op=="init":
        src=a.source.resolve(strict=True)
        check(src.is_dir() and not root.is_relative_to(src) and not src.is_relative_to(root),"原页和输出请使用互不包含的目录")
        files=inventory(src)
        if path.exists():
            old=json.loads(path.read_text(encoding="utf-8-sig"))
            check(old["source"]==str(src) and old["inputs"]==files,"原页清单发生变化，先复核，再另建修订目录")
            return show(old)
        root.mkdir(parents=True,exist_ok=True)
        check(not any(root.iterdir()),"已有其他项目文件，请另起空目录")
        for n,name in enumerate(STEPS,1):
            (root/f"{n:02}_{name}").mkdir()
        (root/"STORY.md").write_text(
            "# 本集主稿\n\n" + "\n\n".join("## "+s for s in (
                "定稿版本和证据","原格、人物动机及不可改项","对白、音色和表演",
                "本轮授权变化","参考图职责、镜号与段号","各段实际可用结尾及接点",
                "评审记录与待验证项","任务回执与剩余预算","下一步与交接")),encoding="utf-8")
        (root/"work").mkdir()
        (root/"references").mkdir()
        (root/"references"/"aesthetic-preferences.md").write_text(
            "# 本集审美和质检标准\n\n## 原作风格与人物识别点\n\n## 空间、动作与声音\n\n## 本轮禁改项与验收依据\n",
            encoding="utf-8")
        save(path,dict(source=str(src),inputs=files,next=1,history=[]))
    state=json.loads(path.read_text(encoding="utf-8-sig"))
    if a.op=="status":
        check(inventory(Path(state["source"]))==state["inputs"],"源文件变更，须核对版本")
    if a.op in ("record","reopen"):
        i=a.step
        check(1<=i<=14 and i<=state["next"],"不能跳步")
        entry=dict(step=i,utc=datetime.now(timezone.utc).isoformat(),action=a.op)
        if a.op=="reopen":
            check(bool(a.reason.strip()),"请记录返修原因")
            entry.update(reason=a.reason)
            state["next"]=i
        else:
            check(i==state["next"],"从已完成阶段返修时先用 reopen")
            proof=a.evidence.resolve(strict=True)
            check(proof.is_file() and proof.stat().st_size and proof.is_relative_to(root) and proof!=path,"需提供本集目录内非空证据文件")
            entry.update(evidence=str(proof.relative_to(root)))
            passed=True
            if i in GATES or a.scores:
                check(a.scores and len(a.scores)==7 and all(0<=x<=10 for x in a.scores),"独审必须有七项有效分数")
                passed=min(a.scores)>=7.5
                entry.update(scores=a.scores)
            if passed and i in CHECKPOINTS:
                items=getattr(a,"item",None)
                check(items,"请用 --item 指定本阶段已验收的交付编号")
                from film_gate import verify_record
                entry["skills"]=[verify_record(root,CHECKPOINTS[i],item) for item in items]
                # A story analysis cannot sign off a script, nor a rough cut a blind screening.
                previous={4:2,12:10}.get(i)
                if previous:
                    used={r["skill_id"] for h in state["history"] if h["step"]==previous
                          for r in h.get("skills",[])}
                    check(not any(r["skill_id"] in used for r in entry["skills"]),
                          "不可复用剧情分析或粗剪的旧签审，请核对本阶段独立 Skill 记录")
            entry.update(passed=passed)
            if passed:
                state["next"]+=1
        state["history"].append(entry)
        save(path,state)
        if entry.get("passed") is False:
            raise ValueError("未通过，已保留记录，修后复审")
    show(state)

if __name__=="__main__":
    if hasattr(sys.stdout,"reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    ap=argparse.ArgumentParser()
    sub=ap.add_subparsers(dest="op",required=True)
    for op in ("init","status","record","reopen"):
        s=sub.add_parser(op)
        s.add_argument("root",type=Path)
        if op=="init":
            s.add_argument("source",type=Path)
        elif op!="status":
            s.add_argument("step",type=int)
            if op=="record":
                s.add_argument("evidence",type=Path)
                s.add_argument("--item",action="append")
                s.add_argument("--scores",type=float,nargs=7)
            else:
                s.add_argument("reason")
    try:
        run(ap.parse_args())
    except (ValueError,OSError,sqlite3.Error) as e:
        raise SystemExit(str(e))
