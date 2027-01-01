"""Re-check a single reviewed Updream job. Read-only unless --execute is explicit."""
import argparse
from datetime import datetime, timezone
import json
import math
from pathlib import Path
import subprocess
import sys
import sqlite3
from film_gate import check_job
from uuid import UUID

from updream_plan import (read, grade, nonempty, need, editorial, inputs,
                          verify, fingerprint, model, fetch)

def approval_time(budget):
    approval=budget.get("third_credit_approval")
    if not isinstance(approval,dict):
        return None
    try:
        raw=approval["confirmed_at"]
        stamp=datetime.fromisoformat(raw[:-1]+"+00:00" if raw.endswith("Z") else raw)
    except (KeyError,AttributeError,TypeError,ValueError) as exc:
        raise ValueError("第三轮确认时间无效") from exc
    need(stamp.tzinfo is not None and stamp<=datetime.now(timezone.utc),"第三轮确认时间应含时区且不能晚于当前时间")
    return stamp

def check_review(plan, ticket, review, budget):
    attempt, prompt_version=plan.get("attempt"), plan.get("prompt_version")
    need(nonempty(plan.get("item")) and all(type(v) is int and 1<=v<=3 for v in (attempt,prompt_version)),
         "缺固定交付编号或制作轮次超限")
    panel="claude" if plan["kind"]=="image" else "codex"
    grade(review,plan["author"],"human" if prompt_version==3 else panel)
    need(review.get("revision")==plan["revision"] and review.get("node")==ticket["node"]
         and review.get("digest")==ticket["digest"],"独审不对应当前版本、节点或指纹")
    need(review.get("scope")=="preflight" and nonempty(review.get("m7")) and
         review.get("continuity_checked") is True,"需提供反惯性检查与连续性依据")
    need(budget.get("digest")==ticket["digest"] and budget.get("node")==ticket["node"],"执行记录不匹配")
    need(budget.get("authorized") is True and nonempty(budget.get("basis")),"缺少本次生成授权依据")
    need(budget.get("history_clear") is True and budget.get("inputs_checked") is True,
         "需先确认引用实物、前段状态和历史任务")
    cost=budget.get("cost")
    remaining=budget.get("remaining")
    need(all(type(x) in (float,int) and math.isfinite(x) for x in (cost,remaining))
         and 0<cost<=remaining,"预计费用缺失或超出剩余授权")
    if 3 in (attempt,prompt_version):
        approval=budget.get("third_credit_approval")
        need(isinstance(approval,dict) and approval.get("by")=="human" and approval.get("approved") is True
             and approval.get("node")==ticket["node"] and approval.get("digest")==ticket["digest"]
             and type(approval.get("cost")) in (int,float) and approval["cost"]==cost
             and nonempty(approval.get("basis")) and nonempty(approval.get("confirmed_at")),
             "第三轮扣积分前必须单独获得用户对本次内容和报价的确认")
    return cost

def cli(args):
    res=subprocess.run(["updream",*args],capture_output=True,timeout=90)
    need(res.returncode==0,"CLI 状态未确认，请检查原任务，勿重复提交")
    record=json.loads(res.stdout.decode("utf-8-sig"))
    need(record.get("ok") is True,"上游未返回成功结果，请查回执与冻结")
    return record["data"]

def preflight(folder):
    need(not any((folder/n).exists() for n in ("submitted.json","receipt.json")),"存在回执或待核提交，停止重复发单")
    plan=read(folder/"plan.json")
    pid=plan["project"]
    need(isinstance(pid,str) and pid.isdigit(),"项目 ID 不正确")
    ticket=read(folder/"checked.json")
    node=ticket["node"]
    need(nonempty(node) and not node.startswith("-"),"节点无效")
    review=read(folder/"review.json")
    budget=read(folder/"execution.json")
    cost=check_review(plan,ticket,review,budget)
    check_job(folder,plan,confirmed_at=approval_time(budget))
    context=editorial(folder,plan)
    params=read(folder/"params.json")
    digest=fingerprint(plan,params,context)
    need(ticket["digest"]==digest==read(folder/"fingerprint.json"),"内容或上游实片改变，请重审")
    m=model(plan["kind"])
    need(m["value"]==ticket["model"],"模型不一致")
    canvas=fetch(pid)
    cfg,actual=inputs(plan,canvas,m)
    need(cfg==read(folder/"config.json") and actual==params,"图序、输入或配置已变化")
    verify(plan,canvas,m,node,cfg,actual)
    key=str(UUID((folder/"key.txt").read_text(encoding="utf-8").strip()))
    return plan,ticket,cost,key

def execute(folder):
    plan,ticket,cost,key=preflight(folder)
    pid=plan["project"]
    balance=cli(["auth","status","--project",pid])["credits"]["balance_credits"]
    need(float(balance)>=cost,"可用积分不足")
    # Do not accept a replacement file between the live check and submission.
    reviewed=read(folder/"params.json")
    need(read(folder/"plan.json")==plan and fingerprint(plan,reviewed,editorial(folder,plan))==ticket["digest"],
         "参数、稿件或接点已变更")
    budget=read(folder/"execution.json")
    need(check_review(plan,ticket,read(folder/"review.json"),budget)==cost,
         "费用变动，请重核预算")
    marker=dict(**ticket,project=pid,key=key,cost=cost,utc=datetime.now(timezone.utc).isoformat())
    check_job(folder,plan,reserve=True,confirmed_at=approval_time(budget))
    with (folder/"submitted.json").open("x",encoding="utf-8") as f:
        json.dump(marker,f)
    sealed=folder/"submitted-params.json"
    with sealed.open("x",encoding="utf-8") as f:
        json.dump(reviewed,f,ensure_ascii=False)
    result=cli(["node","generate",ticket["node"],"--kind",plan["kind"],"--model",ticket["model"],
                "--params-json",str(sealed),"--project",pid,"--idempotency-key",key])
    with (folder/"receipt.json").open("x",encoding="utf-8") as f:
        json.dump(result,f,ensure_ascii=False)
    need(result.get("task_id"),"未收到任务号，先查原节点")
    print("已提交单项",result["task_id"],"请按此任务号追踪")
    if result.get("frozen_credits") is not None:
        need(float(result["frozen_credits"])<=cost,"冻结超过预估，暂停其他发单并对账")

def main():
    p=argparse.ArgumentParser()
    p.add_argument("job",type=Path)
    p.add_argument("--execute",action="store_true",help="付费提交这一个经授权的任务")
    a=p.parse_args()
    job=a.job.resolve(strict=True)
    if a.execute:
        execute(job)
    else:
        plan,ticket,cost,_=preflight(job)
        print("未发单。审核记录与实时画布一致",plan["revision"],ticket["model"],cost)

if __name__=="__main__":
    if hasattr(sys.stdout,"reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    try:
        main()
    except (OSError,ValueError,TypeError,KeyError,sqlite3.Error,subprocess.TimeoutExpired) as e:
        raise SystemExit(str(e))
