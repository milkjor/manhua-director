"""Local per-deliverable review ledger. No model calls or generation requests."""
from pathlib import Path
from contextlib import closing
import argparse
import datetime
import json
import sqlite3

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

def run(db, item, stage, action="status", actor="", note=""):
    key = (item.strip().upper(), stage)
    if not key[0]:
        raise ValueError("缺少固定交付编号")
    with closing(sqlite3.connect(db, timeout=8)) as conn, conn:
        conn.execute("BEGIN IMMEDIATE")
        conn.execute(DDL)
        rows = conn.execute("SELECT state,version,audits,action,actor,note FROM log WHERE item=? COLLATE NOCASE AND stage=? ORDER BY id", key).fetchall()
        state,v,n=rows[-1][:3] if rows else ("ready",0,0)
        if action=="status":
            return {"item":key[0],"stage":stage,"maker":ROLES[stage][0],"reviewer":ROLES[stage][1],"state":state,"v":v,"reviews":n,"history":rows}
        s,v,n=step(state,v,n,stage,action,actor,note)
        conn.execute("INSERT INTO log VALUES(NULL,?,?,?,?,?,?,?,?,?)",
                     (datetime.datetime.now().astimezone().isoformat(timespec="seconds"),*key,action,actor,v,n,s,note))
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
    stage={"script":"story", "character":"image-prompt", "scene":"image-prompt",
           "video":"video-prompt", "audio":"audio-prompt"}[header["stage"]]
    with closing(sqlite3.connect(root/"work"/"film-gate.sqlite3",timeout=8)) as conn, conn:
        conn.execute("BEGIN IMMEDIATE")
        last=conn.execute("SELECT version,state FROM log WHERE item=? COLLATE NOCASE AND stage=? ORDER BY id DESC LIMIT 1",
                          (key,stage)).fetchone()
        if not last or last[1]!="making" or header["revision"].upper()!=f"{key}-V{last[0]}":
            raise ValueError("请核对本集制作记录及版本，需为固定编号-v轮次，且处于 making")
        conn.execute("""CREATE TABLE IF NOT EXISTS drafts (
            item TEXT, stage TEXT, version INTEGER, request TEXT UNIQUE,
            PRIMARY KEY(item,stage,version))""")
        try:
            conn.execute("INSERT INTO drafts VALUES(?,?,?,?)",(key,stage,last[0],header["request"]))
        except sqlite3.IntegrityError as exc:
            raise ValueError("本轮已派稿，请先查原会话，不重复投递") from exc

def check_job(job, plan, *, reserve=False, confirmed_at=None):
    """Verify the episode-wide ledger, even across job directories and sessions."""
    root=ledger_root(job)
    kind, item = plan["kind"], plan["item"]
    if kind not in PAID_MEDIA or not isinstance(item,str) or not item.strip() or item!=item.strip():
        raise ValueError("需固定的交付编号与媒体类型")
    item=item.upper()
    with closing(sqlite3.connect(root/"work"/"film-gate.sqlite3", timeout=8)) as conn, conn:
        conn.execute("BEGIN IMMEDIATE")
        for stage, field, expected in [(kind+"-prompt","prompt_version","approved"), (kind,"attempt","making")]:
            v=plan.get(field)
            last=conn.execute("SELECT version,state FROM log WHERE item=? COLLATE NOCASE AND stage=? ORDER BY id DESC LIMIT 1",
                              (item,stage)).fetchone()
            if type(v) is not int or not 1<=v<=3 or last!=(v,expected):
                raise ValueError(f"{stage} 轮次或状态不符，须有已通过的提示词与当前制作记录")
            if v==3:
                rejection=conn.execute("""SELECT at FROM log WHERE item=? COLLATE NOCASE AND stage=?
                    AND version=2 AND action IN ('revise','reopen') ORDER BY id DESC LIMIT 1""",(item,stage)).fetchone()
                if not rejection or not confirmed_at or confirmed_at<datetime.datetime.fromisoformat(rejection[0]):
                    raise ValueError("第三轮确认不能早于该项二审退回")
        key=(item,kind,plan["attempt"])
        exists=conn.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='paid'").fetchone()
        if exists and conn.execute("SELECT 1 FROM paid WHERE item=? AND kind=? AND attempt=?",key).fetchone():
            raise ValueError("同一交付项此轮已有提交标记，停止重复发单并核账")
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
    a=p.parse_args()
    try:
        print(json.dumps(run(a.db,a.item,a.stage,a.action,a.actor,a.note),ensure_ascii=False))
    except (sqlite3.Error,ValueError) as exc:
        p.error(str(exc))
