"""Local image manifests and evidence. No network, generation or image upload."""
import hashlib
from io import BytesIO
import json
from pathlib import Path
import re
from urllib.parse import urlsplit

GUIDE="manhua-director:references/visual-review.md"
KOREAN=["codex-mj-manhwa-style","codex-mj-manhwa-style:New-Work.md",
        "codex-mj-manhwa-style:V9-AB.md","manhwa-styleboard-antigravity",
        "manhwa-styleboard-antigravity:references/aesthetic-preferences.md"]

def need(ok,msg):
    if not ok:
        raise ValueError(msg)

def label(s):
    return isinstance(s,str) and 0<len(s.strip())<=300 and s.isprintable()

def extra(visual):
    if visual is None:
        return []
    return [GUIDE,"ouyang-taste-radar"]+(KOREAN if visual["mode"]=="manhwa"
        or visual.get("korean") or any(f.get("source")=="mj" for f in visual["files"]) else [])

def local(job,name):
    root=Path(job).resolve(strict=True)
    p=root/name
    need(p.resolve()==p and p.is_file() and p.stat().st_nlink==1,"文件缺失或越界 "+name)
    return p

def digest(job,name):
    try:
        from PIL import Image
    except ImportError:
        raise ValueError("图文任务须在本机安装 Pillow 才能核验图片")
    need(isinstance(name,str) and re.fullmatch(r"[RA][0-9]{2,4}\.(png|jpg|jpeg|webp)",name),
         "图像请使用 R01.png 或 A01.png 等匿名文件名")
    p=local(job,"visual/"+name)
    need(0<p.stat().st_size<=32*1024**2,"请核实图片大小")
    data=p.read_bytes()
    try:
        with Image.open(BytesIO(data),formats=["PNG","JPEG","WEBP"]) as im:
            need(im.format==Image.registered_extensions()["."+name.split(".")[1]]
                 and im.width*im.height<=40000000 and not getattr(im,"is_animated",False),
                 "图片格式或尺寸不符")
            im.load()
    except (OSError,Image.DecompressionBombError,SyntaxError) as exc:
        raise ValueError("无法解码静态图片 "+name) from exc
    return hashlib.sha256(data).hexdigest()

def specification(job,candidate=False):
    name="candidate.json" if candidate else "visual.json"
    obj=json.loads(local(job,name).read_text(encoding="utf-8-sig"))
    need(isinstance(obj,dict) and isinstance(obj.get("files"),list) and obj["files"],"缺图像清单")
    mode="skill" if candidate else obj.get("mode","skill")
    target="本次实物" if candidate else obj.get("target")
    need(mode in ("skill","supplied","work","manhwa","mixed") and label(target),"缺对标类型或目标")
    if mode=="skill":
        need(not obj.get("benchmark"),"已有明确对标时请选择相应来源类型")
    else:
        need(label(obj.get("benchmark")),"先按专业 Skill 判断，仅在用户明确指定对标对象时记录 benchmark")
    for f in obj["files"]:
        need(isinstance(f,dict),"缺图像信息")
        if candidate:
            need(f.get("source")=="candidate","补入的实物必须为候选图")
        elif mode=="skill":
            need(f.get("source") in ("candidate","constraint"),"未指定对标，只可核对待审图和已有项目约束")
    return obj,mode,target

def manifest(job,candidate=False,*,spec=None):
    obj,mode,target=spec if spec is not None else specification(job,candidate)
    sources=set()
    rows=[]
    for f in obj["files"]:
        need(isinstance(f,dict) and label(f.get("origin")) and label(f.get("focus")),"缺图像来源或观察点")
        filename,source=f.get("file"),f.get("source")
        sha=digest(job,filename)
        need(source in ("user","local","mj","web","candidate","constraint")
             and filename.startswith("A" if source=="candidate" else "R"),"请区分参考图与实际候选")
        if source=="mj":
            need(label(f.get("reason")),"先查本地原图，说明板的用途")
        if source=="web":
            url=urlsplit(f["origin"])
            need(url.scheme=="https" and url.hostname and "@" not in url.netloc,"请核实公开出处")
        if source not in ("candidate","constraint"):
            sources.add(source)
        need(not any(r["file"].split(".")[0]==filename.split(".")[0] or r["sha"]==sha for r in rows),
             "图号或图像内容重复")
        rows.append(dict(file=filename,source=source,sha=sha,focus=f["focus"]))
    ok={"skill":not sources,"supplied":bool(sources & {"user","local"}),
        "manhwa":bool(sources & {"user","local","mj"}),"work":"web" in sources,
        "mixed":len(sources)>=2}
    need(ok[mode],"缺少所指定的对标原图，不能降为凭印象审核")
    # Only bind provenance here. Do not forward private paths, board IDs or URLs.
    return dict(mode=mode,target=target,files=rows,korean=obj.get("korean") is True,
                provenance=hashlib.sha256(json.dumps(obj,sort_keys=True).encode()).hexdigest())

def verify_job(job,packet):
    expected=packet.get("visual")
    if expected is not None or (job/"visual.json").exists():
        need(manifest(job)==expected,"图像清单、来源或图片版本已变化")

def has_output(visual):
    return any(f["source"]=="candidate" for f in (visual or {}).get("files",[]))

def blank(visual):
    return {r["file"].split(".")[0]:dict(area="",observed="",use="") for r in visual["files"]}

def check(rows,visual):
    need(isinstance(rows,dict) and set(rows)==set(blank(visual)),"请逐图回报实际观察")
    for k,row in rows.items():
        need(isinstance(row,dict) and set(row)=={"area","observed","use"} and
             all(label(v) and len(v.strip())>=2 and v.strip() not in ("已读","已看","符合","未见","未知","看不到")
                 for v in row.values()),"缺少实际区域、画面事实或落点 "+k)
    need(len({(r["observed"],r["use"]) for r in rows.values()})==len(rows),"不能照抄同一组逐图结论")
    return rows

def directions(visual,actor):
    view="查看普通聊天中与图号对应的实际附件，不扩大读盘权限。" if actor=="claude" else \
         "用能看图的工具打开本任务目录下指定图像，或核对对应的实际附件。"
    return [view+"项目约束图只核指定内容，勿另作画风对标。逐图写 area 区域、observed 可见事实、use 落点或比较和处置。缺图停审。目标 "+visual["target"]]+[
        "visual/"+f["file"]+"  "+f["focus"] for f in visual["files"]]
