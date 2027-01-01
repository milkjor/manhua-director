"""Local per-deliverable review ledger. No model calls or generation requests."""
from pathlib import Path
from contextlib import closing
import argparse
import datetime
import json
import sqlite3
import skill_rules as skills

PAID_MEDIA = {"image", "video"}

ROLES = {
    "brief": ("codex", "gemini"), "story": ("gemini", "codex"),
    "look": ("claude", "codex"), "shot": ("codex", "gemini"),
    "image-prompt": ("gemini", "claude"), "image": ("gemini", "claude"),
    "video-prompt": ("gemini", "codex"), "video": ("gemini", "codex"),
    "audio-prompt": ("gemini", "codex"), "audio": ("codex", "gemini"),
    "edit": ("codex", "gemini"), "export": ("codex", "gemini"),
}
DDL = """CREATE TABLE IF NOT EXISTS log (
    id INTEGER PRIMARY KEY, at TEXT, item TEXT, stage TEXT, action TEXT,
    actor TEXT, version INTEGER, audits INTEGER, state TEXT, note TEXT)"""

def step(state, v, n, stage, action, actor, note):
    maker, reviewer = ROLES[stage]
    if not note.strip():
        raise ValueError("请记录版本、证据、费用授权或停下的原因")
    if state == "approved" and action == "reopen" and actor == "codex" and v < 3:
        return ("repair" if v==1 else "third" if stage in PAID_MEDIA else "ready3"), v, n
    if action == "hold" and state not in {"approved", "stopped", "human"} and actor == "codex":
        return "human", v, n
    if state == "human" and actor == "human" and action == "stop":
        return "stopped", v, n
    if state == "third" and action == "allow-third" and actor == "human":
        return "ready3", v, n
    if state == "third" and action == "stop" and actor == "human":
        return "stopped", v, n
    if state == "final-human" and actor == "human" and action in ("pass", "stop"):
        return ("approved" if action == "pass" else "stopped"), v, n
    if state in {"ready", "repair", "ready3"} and action == "make" and actor == maker and v < 3:
        return "making", v + 1, n
    if state == "making" and action == "deliver" and actor == maker:
        return ("final-human" if v == 3 else "await-review"), v, n
    if state == "await-review" and action == "review" and actor == reviewer and n < 2 and n < v:
        return "reviewing", v, n + 1
    if state == "reviewing" and actor == reviewer:
        if action == "pass":
            return "approved", v, n
        if action == "revise":
            # A third text-only draft may go straight to the user. No third AI review.
            return ("repair" if n == 1 else "third" if stage in PAID_MEDIA else "ready3"), v, n
        if action == "unknown":
            return "human", v, n
    raise ValueError(f"拒绝 {actor}/{action}，当前 {state}，制作 {maker}，审核 {reviewer}，已制作 {v} 版、审核 {n} 次")

def packet_for(conn,key,v,action):
    row=conn.execute("""SELECT s.packet,s.proof FROM log l JOIN skill_use s ON s.event=l.id
        WHERE l.item=? COLLATE NOCASE AND l.stage=? AND l.version=? AND l.action=?
        ORDER BY l.id DESC LIMIT 1""",(*key,v,action)).fetchone()
    if not row:
        raise ValueError("缺少原始 Skill 记录，旧工程须先核实制作与独审依据")
    return json.loads(row[0]),json.loads(row[1])

def skill_event(conn,key,v,action,actor,rules,proof):
    if actor=="human" or action not in ("make","deliver","review","pass","revise"):
        return None
    if action=="make":
        skills.verify(rules,*key,v)
        return rules,None
    original,_=packet_for(conn,key,v,"make")
    if action=="review":
        skills.verify(rules,*key,v)
        if skills.fingerprint(original)!=skills.fingerprint(rules):
            raise ValueError("主审必须使用制作时的同版 Skill 条款")
        packet_for(conn,key,v,"deliver")
        return rules,None
    ident=skills.verify(original,*key,v)
    record=skills.evidence(proof,actor,ident,original["clauses"])
    if action in ("pass","revise"):
        packet_for(conn,key,v,"review")
        _,author=packet_for(conn,key,v,"deliver")
        if record["applied"]==author["applied"]:
            raise ValueError("主审不能照抄制作人的 Skill 执行记录")
    return original,record

def run(db, item, stage, action="status", actor="", note="", *, rules=None,proof=None):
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
        s,v,n=step(state,v,n,stage,action,actor,note)
        checked=skill_event(conn,key,v,action,actor,rules,proof)
        event=conn.execute("INSERT INTO log VALUES(NULL,?,?,?,?,?,?,?,?,?)",
                     (datetime.datetime.now().astimezone().isoformat(timespec="seconds"),*key,action,actor,v,n,s,note))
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
    skills.evidence(writer,maker,ident,packet["clauses"])
    if v<3:
        _,judge=packet_for(conn,key,v,"pass")
        skills.evidence(judge,reviewer,ident,packet["clauses"])
        if record is not None and skills.evidence(record,reviewer,ident,packet["clauses"])!=judge:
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
                if reply.get("skill_id")!=ident or reply.get("applied")!=maker["applied"]:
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
    a=p.parse_args()
    try:
        print(json.dumps(run(a.db,a.item,a.stage,a.action,a.actor,a.note,
              rules=skills.load(a.rules) if a.rules else None, proof=skills.load(a.proof) if a.proof else None),ensure_ascii=False))
    except (OSError,KeyError,sqlite3.Error,ValueError) as exc:
        p.error(str(exc))
