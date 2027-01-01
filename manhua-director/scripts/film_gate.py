"""Local per-deliverable review ledger. No model calls or generation requests."""
from pathlib import Path
from contextlib import closing
import argparse
import datetime
import json
import sqlite3
import skill_rules as skills
import visual_review as vis

READS=Path.home()/".config/agent-cast/manhua-reader/reads.jsonl"

from shared import PAID_MEDIA, ROLES, step

DDL = """CREATE TABLE IF NOT EXISTS log (
    id INTEGER PRIMARY KEY, at TEXT, item TEXT, stage TEXT, action TEXT,
    actor TEXT, version INTEGER, audits INTEGER, state TEXT, note TEXT)"""

def packet_for(conn,key,v,action):
    row=conn.execute("""SELECT s.packet,s.proof FROM log l JOIN skill_use s ON s.event=l.id
        WHERE l.item=? COLLATE NOCASE AND l.stage=? AND l.version=? AND l.action=?
        ORDER BY l.id DESC LIMIT 1""",(*key,v,action)).fetchone()
    if not row:
        raise ValueError("缺少原始 Skill 记录，旧工程须先核实制作与独审依据")
    return json.loads(row[0]),json.loads(row[1])

def receipts(conn,key,v,action,ids,clauses):
    event="make" if action=="deliver" else "review"
    row=conn.execute("SELECT at FROM log WHERE item=? AND stage=? AND version=? AND action=? ORDER BY id DESC LIMIT 1",
                     (*key,v,event)).fetchone()
    if not row or not READS.is_file() or len(set(ids))!=len(ids):
        raise ValueError("缺本机本轮实读记录")
    start=datetime.datetime.fromisoformat(row[0])
    end=datetime.datetime.now(datetime.timezone.utc)
    matches={}
    with READS.open(encoding="utf-8") as f:
        for line in f:
            item=json.loads(line)
            if item["receipt"] in ids and start<=datetime.datetime.fromisoformat(item["utc"])<=end:
                matches[item["receipt"]]=item["documents"]
    if len(matches)!=len(ids):
        raise ValueError("回执缺失、早于本次派单或时间不符")
    found=skills.routes.paths()
    for name,entry in clauses.items():
        body=skills.source(name,found)
        quote=entry["quote"].strip()
        first=body[:body.index(quote)].count("\n")+1
        last=first+len(quote.splitlines())-1
        if not any(d["id"]==name and d["version"]==entry["hash"] and
                   d["first"]<=first and d["last"]>=last for group in matches.values() for d in group):
            raise ValueError("本机回执未覆盖此版本和条款 "+name)
    conn.execute("CREATE TABLE IF NOT EXISTS consumed (receipt TEXT PRIMARY KEY)")
    try:
        conn.executemany("INSERT INTO consumed VALUES(?)",[(i,) for i in ids])
    except sqlite3.IntegrityError:
        raise ValueError("本集已用过该回执")

def skill_event(conn,key,v,action,actor,rules,proof,job=None):
    if actor=="human" or action not in ("make","deliver","review","pass","revise"):
        return None
    if action=="make":
        skills.verify(rules,*key,v)
        if job is not None:
            vis.verify_job(job,rules)
        elif rules.get("visual"):
            raise ValueError("图文任务须指定材料目录")
        return rules,None
    original,_=packet_for(conn,key,v,"make")
    if job is not None:
        vis.verify_job(job,original)
    elif original.get("visual"):
        raise ValueError("图文任务须指定材料目录")
    if action=="review":
        skills.verify(rules,*key,v)
        if skills.fingerprint(original)!=skills.fingerprint(rules):
            raise ValueError("主审必须使用制作时的同版 Skill 条款")
        _,author=packet_for(conn,key,v,"deliver")
        if "candidate_id" in author and skills.candidate_id(skills.fingerprint(original),
                original.get("visual"),vis.manifest(job,True))!=author["candidate_id"]:
            raise ValueError("实物已变化")
        return rules,None
    ident=skills.verify(original,*key,v)
    visual=original.get("visual")
    record=skills.evidence(proof,actor,ident,original["clauses"],visual)
    if actor=="claude":
        receipts(conn,key,v,action,record["read_receipts"],original["clauses"])
    if key[1]=="image" and not vis.has_output(visual):
        if job is None:
            raise ValueError("请提供本次实物与逐图记录")
        current=vis.manifest(job,True)
        cid=skills.candidate_id(ident,visual,current)
        if proof.get("candidate_id")!=cid:
            raise ValueError("实际候选版本不匹配")
        record.update(candidate_id=cid,candidates=vis.check(proof.get("candidates"),current))
    if action in ("pass","revise"):
        packet_for(conn,key,v,"review")
        _,author=packet_for(conn,key,v,"deliver")
        if record.get("candidate_id")!=author.get("candidate_id"):
            raise ValueError("交付后候选图发生变化")
        if any(k in record and record[k]==author.get(k) for k in ("applied","images","candidates")):
            raise ValueError("主审不能照抄制作人的 Skill 执行记录")
    return original,record

def run(db, item, stage, action="status", actor="", note="", *, rules=None,proof=None,job=None,paid=False):
    key = (item.strip().upper(), stage)
    if not key[0]:
        raise ValueError("缺少固定交付编号")
    with closing(sqlite3.connect(db, timeout=8)) as conn, conn:
        conn.execute("BEGIN IMMEDIATE")
        conn.execute(DDL)
        conn.execute("""CREATE TABLE IF NOT EXISTS skill_use (
            event INTEGER PRIMARY KEY, packet TEXT NOT NULL, proof TEXT NOT NULL)""")
        rows = conn.execute("SELECT state,version,audits,action,actor,note FROM log WHERE item=? COLLATE NOCASE AND stage=? ORDER BY id", key).fetchall()
        state,v,n=rows[-1][:3] if rows else ("ready",0,0)
        if action=="status":
            return {"item":key[0],"stage":stage,"maker":ROLES[stage][0],"reviewer":ROLES[stage][1],"state":state,"v":v,"reviews":n,"history":rows}
        conn.execute("CREATE TABLE IF NOT EXISTS costs (item TEXT, stage TEXT, PRIMARY KEY(item,stage))")
        if paid:
            conn.execute("INSERT OR IGNORE INTO costs VALUES(?,?)",key)
        charged=bool(conn.execute("SELECT 1 FROM costs WHERE item=? AND stage=?",key).fetchone())
        if charged and state=="ready3" and rows[-1][3]!="allow-third":
            state="third"
        s,v,n=step(state,v,n,stage,action,actor,note,paid=charged)
        checked=skill_event(conn,key,v,action,actor,rules,proof,job)
        event=conn.execute("INSERT INTO log VALUES(NULL,?,?,?,?,?,?,?,?,?)",
                     (datetime.datetime.now().astimezone().isoformat(),*key,action,actor,v,n,s,note))
        if checked:
            conn.execute("INSERT INTO skill_use VALUES(?,?,?)",
                         (event.lastrowid,*(json.dumps(x,ensure_ascii=False) for x in checked)))
        return {"item":key[0],"stage":stage,"state":s,"v":v,"reviews":n}

def ledger_root(job):
    root = next((p for p in (job,*job.parents) if (p/"episode.json").is_file()), None)
    if root is None or not (root/"work"/"film-gate.sqlite3").is_file():
        raise ValueError("缺本集轮次账本，请先核对实际历史，不能重置次数")
    return root

def reserve_draft(job, item, header):
    """Reserve one author request per deliverable, even across folders."""
    root=ledger_root(job)
    key=item.strip().upper()
    stage=skills.DRAFT[header["stage"]]
    with closing(sqlite3.connect(root/"work"/"film-gate.sqlite3",timeout=8)) as conn, conn:
        conn.execute("BEGIN IMMEDIATE")
        last=conn.execute("SELECT version,state FROM log WHERE item=? COLLATE NOCASE AND stage=? ORDER BY id DESC LIMIT 1",
                          (key,stage)).fetchone()
        if not last or last[1]!="making" or header["revision"].upper()!=f"{key}-V{last[0]}":
            raise ValueError("请核对本集制作记录及版本，需为固定编号-v轮次，且处于 making")
        packet,_=packet_for(conn,(key,stage),last[0],"make")
        if header.get("contract")!=3 or header.get("skill_id")!=skills.verify(packet,key,stage,last[0]):
            raise ValueError("派稿缺少与制作记录相同的 Skill 条款")
        conn.execute("""CREATE TABLE IF NOT EXISTS drafts (
            item TEXT, stage TEXT, version INTEGER, request TEXT UNIQUE,
            PRIMARY KEY(item,stage,version))""")
        try:
            conn.execute("INSERT INTO drafts VALUES(?,?,?,?)",(key,stage,last[0],header["request"]))
        except sqlite3.IntegrityError as exc:
            raise ValueError("本轮已派稿，请先查原会话，不重复投递") from exc

def approved(conn,key,v,record=None):
    packet,writer=packet_for(conn,key,v,"deliver")
    ident=skills.verify(packet,*key,v)
    maker,reviewer=ROLES[key[1]]
    skills.evidence(writer,maker,ident,packet["clauses"],packet.get("visual"))
    if v<3:
        _,judge=packet_for(conn,key,v,"pass")
        skills.evidence(judge,reviewer,ident,packet["clauses"],packet.get("visual"))
        if record is not None and any(record.get(k)!=val for k,val in judge.items()):
            raise ValueError("主审 Skill 记录与该项实际签审不一致")
    if record is not None and record.get("skill_id")!=ident:
        raise ValueError("验收文件与本项 Skill 编号不一致")
    return ident,writer

def verify_record(root,stage,item,record=None):
    db=root/"work"/"film-gate.sqlite3"
    if not db.is_file():
        raise ValueError("缺少本集 Skill 账本")
    key=(item.strip().upper(),stage)
    with closing(sqlite3.connect(db)) as conn:
        last=conn.execute("SELECT version,state FROM log WHERE item=? COLLATE NOCASE AND stage=? ORDER BY id DESC LIMIT 1",key).fetchone()
        if not last or last[1]!="approved":
            raise ValueError("缺少已确认的本项制作和独审记录")
        if record is not None and record.get("attempt")!=last[0]:
            raise ValueError("上段实片 Skill 验收轮次已变")
        ident,_=approved(conn,key,last[0],record)
        return dict(item=key[0],stage=stage,v=last[0],skill_id=ident)

def check_job(job, plan, *, reserve=False, confirmed_at=None):
    """Verify the episode-wide ledger, even across job directories and sessions."""
    root=ledger_root(job)
    kind, item = plan["kind"], plan["item"]
    if kind not in PAID_MEDIA or not isinstance(item,str) or not item.strip() or item!=item.strip():
        raise ValueError("需固定的交付编号与媒体类型")
    item=item.upper()
    with closing(sqlite3.connect(root/"work"/"film-gate.sqlite3", timeout=8)) as conn, conn:
        conn.execute("BEGIN IMMEDIATE")
        key=(item,kind,plan["attempt"])
        exists=conn.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='paid'").fetchone()
        if exists and conn.execute("SELECT 1 FROM paid WHERE item=? AND kind=? AND attempt=?",key).fetchone():
            raise ValueError("同一交付项此轮已有提交标记，停止重复发单并核账")
        for stage, field, expected in [(kind,"attempt","making"), (kind+"-prompt","prompt_version","approved")]:
            v=plan.get(field)
            last=conn.execute("SELECT version,state FROM log WHERE item=? COLLATE NOCASE AND stage=? ORDER BY id DESC LIMIT 1",
                              (item,stage)).fetchone()
            if type(v) is not int or not 1<=v<=3 or last!=(v,expected):
                raise ValueError(f"{stage} 轮次或状态不符，须有已通过的提示词与当前制作记录")
            if expected=="approved":
                ident,maker=approved(conn,(item,stage),v,skills.load(job/"review.json"))
                reply=skills.load(job/"reply.json")
                if any(reply.get(k)!=val for k,val in maker.items()):
                    raise ValueError("生成回稿与 Skill 制作记录不一致")
            else:
                packet,_=packet_for(conn,(item,stage),v,"make")
                skills.verify(packet,item,stage,v)
            if v==3:
                rejection=conn.execute("""SELECT at FROM log WHERE item=? COLLATE NOCASE AND stage=?
                    AND version=2 AND action IN ('revise','reopen') ORDER BY id DESC LIMIT 1""",(item,stage)).fetchone()
                if not rejection or not confirmed_at or confirmed_at<datetime.datetime.fromisoformat(rejection[0]):
                    raise ValueError("第三轮确认不能早于该项二审退回")
        if reserve:
            conn.execute("""CREATE TABLE IF NOT EXISTS paid (
                 item TEXT, kind TEXT, attempt INTEGER, job TEXT,
                 PRIMARY KEY(item,kind,attempt))""")
            conn.execute("INSERT INTO paid VALUES(?,?,?,?)", (*key,str(job.relative_to(root))))

if __name__=="__main__":
    import sys
    if hasattr(sys.stdout,"reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("db",type=Path)
    p.add_argument("item")
    p.add_argument("stage",choices=ROLES)
    p.add_argument("action",nargs="?",default="status",choices="status make deliver review pass revise unknown hold allow-third stop reopen".split())
    p.add_argument("actor",nargs="?",default="")
    p.add_argument("note",nargs="?",default="")
    p.add_argument("--rules",type=Path,help="make、review 使用同一份 rules.json")
    p.add_argument("--proof",type=Path,help="deliver、模型 pass 或 revise 提供独立执行证据")
    p.add_argument("--paid",action="store_true",help="此项涉及积分，第三轮先经用户明确同意")
    a=p.parse_args()
    try:
        print(json.dumps(run(a.db,a.item,a.stage,a.action,a.actor,a.note,
              paid=a.paid,job=(a.rules or a.proof).parent if a.rules or a.proof else None,
              rules=skills.load(a.rules) if a.rules else None, proof=skills.load(a.proof) if a.proof else None),ensure_ascii=False))
    except (OSError,KeyError,sqlite3.Error,ValueError) as exc:
        p.error(str(exc))
