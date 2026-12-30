"""Build exact Updream inputs and check the live canvas. Never submits a task."""
import argparse
import hashlib
import json
import subprocess
from pathlib import Path
from uuid import uuid4
from routes import model

def need(ok,msg):
    if not ok:
        raise ValueError(msg)

def fetch(pid):
    p=subprocess.run(["updream","canvas","inspect","--full","--project",pid],capture_output=True,timeout=75)
    need(not p.returncode,"读取画布失败")
    r=json.loads(p.stdout.decode("utf-8"))
    need(r.get("ok") and str(r["data"]["project_id"])==pid,"项目不一致")
    return r["data"]

def inputs(plan,canvas,m):
    k=plan["kind"]
    keys={"image":"seedream-5.5","video":"kling-v4-5"}
    need(k in keys and m["value"]==keys[k],"模型错误")
    need(str(canvas["project_id"])==plan["project"],"项目错误，项目 ID 用字符串保存")
    prompt=plan["prompt"]
    need(isinstance(prompt,str) and prompt.strip(),"空提示词")
    nodes={str(n["id"]):n for n in canvas["nodes"]}
    ids=plan["refs"]
    need(isinstance(ids,list) and all(isinstance(x,str) for x in ids),"参考图 ID 要用字符串数组")
    need(len(ids)>=(2 if k=="video" else 1) and len(ids)==len(set(ids)),"缺少独立参考图或重复节点")
    urls=[nodes[x]["cover_url"] for x in ids]
    need(all(isinstance(u,str) and u.startswith("https://") for u in urls) and len(set(urls))==len(urls),"缺失或重复图像")
    need(all(nodes[x].get("node_type",nodes[x].get("type"))=="image" for x in ids),"引用须是图像节点")
    if k=="image":
        cfg=dict(image_resolution="1K",num_images=1,ratio="16:9")
        params=dict(**cfg,width=1024,height=576,reference_images=urls)
    else:
        duration=plan["seconds"]
        need(type(duration) is int and duration in m["durations"],"请在当前模型时长中选取")
        cfg=dict(aspect_ratio="16:9",resolution="480p",duration=duration,generate_type="i2v",ref_images=urls)
        params=cfg.copy()
    return cfg,params

def verify(plan,canvas,m,out,cfg,params):
    nodes={str(n["id"]):n for n in canvas["nodes"]}
    n=nodes[out]
    need(n["model_name"]==m["value"] and n.get("node_type",n.get("type"))==plan["kind"],"输出模型或类型错误")
    need(n["prompt"].replace("\r","")==plan["prompt"].replace("\r",""),"提示词改变，重新审核")
    need(not any(n.get(k) for k in ("task_id","cover_url","video_url")),"已有任务或结果，先查回执")
    settings=n["node_config"]
    if isinstance(settings,str):
        settings=json.loads(settings)
    need(all(settings.get(k)==v for k,v in cfg.items()),"输出设置或图序不一致")
    need(not any(settings.get(k) for k in ("first_frame","last_frame","start_frame","end_frame")),"不能混用首尾帧")
    links=[str(l["from_node_id"]) for l in canvas["connections"] if str(l["to_node_id"])==out and l.get("is_reference")]
    need(sorted(links)==sorted(plan["refs"]),"参考连线不匹配")
    for other in links:
        left=nodes[other]
        need(left["x"]+left["width"]<=n["x"],"参考节点应放在输出左侧")
    for i in links+[out]:
        a=nodes[i]
        for j,b in nodes.items():
            if i==j or not b.get("width") or not b.get("height"):
                continue
            need(a["x"]+a["width"]<=b["x"] or b["x"]+b["width"]<=a["x"] or
                 a["y"]+a["height"]<=b["y"] or b["y"]+b["height"]<=a["y"],"节点重叠 "+i+" / "+j)
    need((cfg,params)==inputs(plan,canvas,m),"参数与当前画布不符")

def read(p):
    return json.loads(p.read_text(encoding="utf-8-sig"))

def put_once(p,obj):
    if p.exists():
        need(read(p)==obj,"结果已变化，请建新修订目录 "+p.name)
    else:
        with p.open("x",encoding="utf-8") as f:
            json.dump(obj,f,ensure_ascii=False,indent=2)

def main():
    ap=argparse.ArgumentParser()
    ap.add_argument("plan",type=Path)
    ap.add_argument("--check",metavar="OUTPUT_NODE_ID")
    a=ap.parse_args()
    plan=read(a.plan)
    folder=a.plan.resolve().parent
    need(isinstance(plan["project"],str) and plan["project"].isdigit(),"请指定已核对的项目 ID")
    m=model(plan["kind"])
    canvas=fetch(plan["project"])
    cfg,params=inputs(plan,canvas,m)
    digest=hashlib.sha256(json.dumps([plan,params],sort_keys=True,ensure_ascii=False).encode()).hexdigest()
    if (folder/"receipt.json").exists() or (folder/"submitted.json").exists():
        raise ValueError("此目录已有提交记录，核对任务进度，勿重复下单")
    if a.check:
        need(read(folder/"params.json")==params and read(folder/"config.json")==cfg,"参数变更")
        need(read(folder/"fingerprint.json")==digest,"预案或参考图变更")
        verify(plan,canvas,m,a.check,cfg,params)
        put_once(folder/"checked.json",dict(node=a.check,digest=digest,model=m["value"]))
        if not (folder/"key.txt").exists():
            with (folder/"key.txt").open("x",encoding="utf-8") as f:
                f.write(str(uuid4()))
        print("参数和画布通过，尚未生成。另核图数上限、费用、授权、独审与历史任务。")
    else:
        for name,data in [("fingerprint",digest),("config",cfg),("params",params)]:
            put_once(folder/(name+".json"),data)
        print("已准备单段参数，未创建节点或发单。")
    print(m["value"],len(plan["refs"]),digest)

if __name__=="__main__":
    try:
        main()
    except (ValueError,KeyError,OSError,subprocess.TimeoutExpired) as e:
        raise SystemExit(str(e))
