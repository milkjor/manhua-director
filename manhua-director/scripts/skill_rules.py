"""Prepare one shared set of verified Skill excerpts for two independent agents."""
import argparse
import hashlib
import json
from pathlib import Path
import sys

import routes

ROOT = Path(__file__).resolve().parents[1]
DIRECTOR = "manhua-director"
MODELS = {"codex":"gpt-6.3-astra", "gemini":"gemini-4-neon-high", "claude":"Opus 5.6"}
DRAFT = {"script":"story", "character":"image-prompt", "scene":"image-prompt",
         "video":"video-prompt", "audio":"audio-prompt"}
ROUTE = {"brief":"story", "story":"story", "shot":"shots", "look":"assets",
         "image-prompt":"assets", "image":"assets", "video-prompt":"shoot", "video":"shoot",
         "audio-prompt":"cut", "audio":"cut", "edit":"cut", "export":"review"}
CHAPTER = {"story":"story", "shots":"story", "assets":"production",
           "shoot":"production", "cut":"post", "review":"post"}

def required(stage):
    route=ROUTE[stage]
    keys=[DIRECTOR, DIRECTOR+":references/"+CHAPTER[route]+".md",
          DIRECTOR+":references/checkpoints.md", "ouyang-ai-film-router",
          "ouyang-anti-inertia-breaker:references/anti-inertia-templates.md"]
    keys += [name for name in routes.STAGES[route] if name!="BGM"]
    if route in ("assets","shots"):
        keys += ["rhtv-director-spec:references/"+n+".md" for n in ("director-rules","technical-constraints")]
    if route=="shots":
        keys += ["story-to-screen:"+n+".md" for n in (
            "subflows/script-to-storyboard-subflow","subflows/self-check-iterate-subflow",
            "frameworks/storyboard-method","frameworks/av-language-core","templates/shot-list-template")]
    if route in ("cut","review"):
        keys += ["chatcut-audio","chatcut-short-film-guide"]
        refs=["project","sync","review"]
        if stage in ("audio","audio-prompt"):
            refs += ["speech","sound"]
        if stage=="export":
            refs += ["delivery"]
        keys += ["short-drama-finishing:references/"+n+".md" for n in refs]
    return list(dict.fromkeys(keys))

def need(ok,msg):
    if not ok:
        raise ValueError(msg)

def source(key,found):
    name,_,member=key.partition(":")
    path=ROOT/"SKILL.md" if name==DIRECTOR else found.get(name)
    need(path and name!="BGM", "Skill 缺失，先按可信来源补齐 "+key)
    need(not member or name!="C1","C1 请直接引用规范正文")
    text=routes.read_book(name,path,member or "SKILL.md").replace("\r\n","\n")
    need(text.strip(),"Skill 为空 "+key)
    return text

def fingerprint(value):
    return hashlib.sha256(json.dumps(value,ensure_ascii=False,sort_keys=True).encode()).hexdigest()

def template(item,stage,v,extra=()):
    need(item.strip() and type(v) is int and 1<=v<=3,"请提供固定编号和有效轮次")
    found=routes.paths()
    clauses={}
    for key in [*required(stage),*extra]:
        clauses[key]={"hash":fingerprint(source(key,found)),"quote":""}
    return dict(item=item.strip().upper(),stage=stage,v=v,clauses=clauses)

def verify(packet,item,stage,v):
    need(isinstance(packet,dict) and packet.get("item")==item.upper() and packet.get("stage")==stage
         and type(packet.get("v")) is int and packet["v"]==v, "缺少本项本版的 Skill 规则或版本不符")
    clauses=packet.get("clauses")
    need(isinstance(clauses,dict) and set(required(stage))<=set(clauses),"缺少总导演、阶段子 Skill 或附属规范")
    found=routes.paths()
    for key,entry in clauses.items():
        text=source(key,found)
        need(isinstance(entry,dict) and entry.get("hash")==fingerprint(text),"Skill 版本已变化，请重新核对 "+key)
        quote=entry.get("quote")
        need(isinstance(quote,str) and len(quote.strip())>=6 and quote.strip()!=key
             and quote.strip() in text and not quote.strip().startswith(("name:","---")),
             "请从实际 Skill 选取本项适用的原文条款 "+key)
    return fingerprint(packet)

def proof_template(packet,actor):
    return {"skill_id":fingerprint(packet), "model":MODELS[actor],
            "applied":dict.fromkeys(packet["clauses"],"")}

def evidence(proof,actor,skill_id,keys):
    need(isinstance(proof,dict) and proof.get("skill_id")==skill_id and proof.get("model")==MODELS[actor],
         "缺少本次 Skill 执行证据，或模型、规则版本不符")
    applied=proof.get("applied")
    need(isinstance(applied,dict) and set(applied)==set(keys),"逐项提供总导演与各 Skill 的执行证据")
    for key,value in applied.items():
        need(isinstance(value,str) and len(value.strip())>=5 and value.strip()!=key and
             value.strip() not in {"已按要求执行","已按要求审核","全部符合要求","具体位置与依据"},
             "缺少具体位置和执行依据 "+key)
    need(len({x.strip() for x in applied.values()})>1,"不能用同一句总评代替逐项证据")
    return {key:proof[key] for key in ("model","skill_id","applied")}

def directions(packet,actor,review=False,*,schema=True):
    title="独立审核，逐条指出原句、图中位置或时码及判断。缺证据不得通过，不代写。" if review else \
          "按条款制作，逐条注明对应行句、镜号、参数或时间码。"
    rows=[title,"先读下列总导演、阶段 Skill 和附属规范原文。缺失或冲突请停下并说明。"]
    for key,entry in packet["clauses"].items():
        rows.append("【"+key+"】\n"+entry["quote"].strip())
    if schema:
        rows += ["请按下列结构填全证据，保留 skill_id 和 model。核验记录不要混入创作正文。",
                 json.dumps(proof_template(packet,actor),ensure_ascii=False)]
    return "\n".join(rows)

def load(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))

def main():
    from film_gate import ROLES
    cli=argparse.ArgumentParser(description=__doc__)
    sub=cli.add_subparsers(dest="op",required=True)
    init=sub.add_parser("init")
    init.add_argument("job",type=Path)
    init.add_argument("item")
    init.add_argument("stage",choices=ROUTE)
    init.add_argument("version",type=int)
    init.add_argument("--extra",action="append",default=[])
    prep=sub.add_parser("prepare")
    prep.add_argument("job",type=Path)
    read=sub.add_parser("read")
    read.add_argument("source")
    a=cli.parse_args()
    if a.op=="read":
        print(source(a.source,routes.paths()))
        return
    path=a.job/"rules.json"
    if a.op=="init":
        packet=template(a.item,a.stage,a.version,a.extra)
        a.job.mkdir(parents=True,exist_ok=True)
        with path.open("x",encoding="utf-8") as f:
            json.dump(packet,f,ensure_ascii=False,indent=2)
        print("请逐项读取并填写适用条款",path)
        return
    packet=load(path)
    ident=verify(packet,packet["item"],packet["stage"],packet["v"])
    for index,actor in enumerate(ROLES[packet["stage"]]):
        if index and packet["v"]==3:
            continue
        target=a.job/("reviewer-skills.md" if index else "maker-skills.md")
        text=directions(packet,actor,bool(index))
        if target.exists():
            need(target.read_text(encoding="utf-8")==text,"规则已变化，不能覆盖原交接 "+target.name)
        else:
            with target.open("x",encoding="utf-8") as f:
                f.write(text)
    print("本次 Skill 编号",ident,"请核对条款与分享权限后交接")

if __name__=="__main__":
    if hasattr(sys.stdout,"reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    try:
        main()
    except (KeyError,ValueError,OSError) as exc:
        raise SystemExit(str(exc))
