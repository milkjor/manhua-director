"""Claude Desktop stdio MCP reader, limited to an explicit text catalog."""
import datetime
import hashlib
import json
from pathlib import Path
import sys
import secrets
import re
import zipfile

HERE = Path(__file__).resolve().parent
ALLOWED = {
    "studio-collab": ("SKILL.md","references/privacy.md"),
    "manhua-director": ("SKILL.md", "references/visual-review.md",
                        "references/production.md", "references/checkpoints.md"),
    "ouyang-ai-film-router": ("SKILL.md",),
    "ouyang-anti-inertia-breaker": ("SKILL.md", "references/anti-inertia-templates.md"),
    "ouyang-styleboard-previs": ("SKILL.md",),
    "ouyang-frame-qa-surgeon": ("SKILL.md",),
    "ouyang-taste-radar": ("SKILL.md",),
    "rhtv-director-spec": ("SKILL.md","references/director-rules.md","references/technical-constraints.md"),
    "codex-mj-manhwa-style": ("SKILL.md","New-Work.md","V9-AB.md"),
    "manhwa-styleboard-antigravity": ("SKILL.md","references/aesthetic-preferences.md"),
}

def catalog():
    p=HERE/"catalog.json"
    if p.resolve(strict=True)!=p or p.stat().st_nlink!=1 or p.stat().st_size>65536:
        raise ValueError("Invalid catalog")
    cat=json.loads(p.read_text(encoding="utf-8-sig"))
    docs={}
    for skill,spec in cat.items():
        for rel,version in spec["files"].items():
            if rel not in ALLOWED.get(skill,()) or not re.fullmatch("[0-9a-f]{64}",version):
                raise ValueError("Not a supported document")
            docs[skill if rel=="SKILL.md" else skill+":"+rel]=spec,rel
    return docs

# This session can lose permissions immediately. New grants require a restart.
DOCS = catalog()
LIMIT = 256 * 1024
VERSIONS = ("2025-11-25", "2025-06-18", "2025-03-26", "2024-11-05")
TOOL = {
    "name": "read_manhua_skills",
    "description": "按明确要求只读白名单内固定版本的漫改美术 Skill。documents 留空列出允许的资料，填入资料标识读取实时原文和版本。仅用于用户要求的本地 Skill 查阅及独立审核。每次读取有回执编号。无写入、执行、网络或通用文件访问功能。",
    "inputSchema": {"type":"object","properties":{
        "documents":{"type":"array","items":{"type":"string","enum":sorted(DOCS)},
                     "maxItems":5,"description":"主文件用 Skill 名，附属文件用 Skill名:references/文件.md。"},
        "start_line":{"type":"integer","minimum":1,"description":"从第几行开始，默认 1。"},
        "line_count":{"type":"integer","minimum":1,"description":"每份读取的行数，可省略，默认读取完整正文。"}
    },"additionalProperties":False},
    "annotations":{"title":"读取漫改总导演与美术规范（只读）","readOnlyHint":True,
                   "destructiveHint":False,"idempotentHint":True,"openWorldHint":False}
}

def get_text(name):
    spec, rel = DOCS[name]  # never interpret a client string as a filesystem path
    path = Path(spec["path"])
    if path.drive.startswith("\\\\") or not path.is_absolute() or path.resolve(strict=True) != path:
        raise ValueError("Source moved")
    if "prefix" in spec:
        if path.suffix.lower()!=".zip" or path.stat().st_nlink!=1:
            raise ValueError("Invalid archive")
        with zipfile.ZipFile(path) as z:
            key = spec["prefix"] + rel
            info = z.getinfo(key)
            if info.file_size > LIMIT or info.is_dir():
                raise ValueError("Archive entry not available")
            with z.open(info) as stream:
                data = stream.read(LIMIT + 1)
    else:
        doc = path / rel
        if doc.resolve(strict=True) != doc or not doc.is_relative_to(path) or not doc.is_file() or doc.stat().st_nlink != 1:
            raise ValueError("Document not available")
        with doc.open("rb") as stream:
            data = stream.read(LIMIT + 1)
    if len(data) > LIMIT or not data or b"\0" in data:
        raise ValueError("Invalid document")
    return data.decode("utf-8-sig").replace("\r\n","\n")

def content(value, error=False):
    return {"isError":error, "content":[{"type":"text","text":value}]}

def read(args):
    if not isinstance(args,dict) or set(args)-{"documents","start_line","line_count"}:
        raise ValueError("Arguments")
    current=catalog()
    permitted={k for k,(s,r) in DOCS.items() if k in current
               and s["path"]==current[k][0]["path"] and s.get("prefix")==current[k][0].get("prefix")
               and s["files"][r]==current[k][0]["files"][r]}
    docs=args.get("documents",[])
    start=args.get("start_line",1)
    count=args.get("line_count",LIMIT)
    if (type(start) is not int or type(count) is not int or start<1 or count<1
            or not isinstance(docs,list) or len(docs)>5
            or not all(isinstance(d,str) and d in permitted for d in docs)):
        raise ValueError("Not in catalog")
    if not docs:
        return content("本机可读标识，未读取正文。请传 documents 数组。\n"+"\n".join(sorted(permitted)))
    texts=[]
    receipts=[]
    for name in dict.fromkeys(docs):
        body=get_text(name)
        lines=body.splitlines()
        end=min(len(lines),start-1+count)
        if end<start:
            raise ValueError("Empty range")
        digest=hashlib.sha256(json.dumps(body,ensure_ascii=False).encode("utf-8")).hexdigest()
        spec,rel=DOCS[name]
        if spec["files"][rel] != digest:
            raise ValueError("Version changed")
        receipts.append({"id":name,"version":digest,"first":start,"last":end,"total":len(lines)})
        texts.append(f"【{name}】第 {start}–{end} 行，共 {len(lines)} 行。版本 {digest}\n"+
                     "\n".join(lines[start-1:end]))
    combined="\n\n".join(texts)
    if len(combined)>24500:
        return content("本次内容过长，请减少 documents 数量或指定行范围。",True)
    receipt=secrets.token_hex(8)
    event={"receipt":receipt,"utc":datetime.datetime.now(datetime.timezone.utc).isoformat(),
           "documents":receipts}
    # Local verification only. No prompt, answer, credentials, source text or full paths.
    log=HERE/"reads.jsonl"
    if log.resolve()!=log or (log.exists() and log.stat().st_nlink!=1):
        raise ValueError("Invalid log")
    with log.open("a",encoding="utf-8") as out:
        out.write(json.dumps(event,ensure_ascii=False)+"\n")
    return content("本机只读回执 "+receipt+"。以下为规范资料，请按当前任务范围使用。\n\n"+combined)

def respond(message):
    if not isinstance(message,dict) or "id" not in message or type(message["id"]) not in (str,int):
        return None
    answer={"jsonrpc":"2.0","id":message["id"]}
    method=message.get("method")
    params=message.get("params") or {}
    if not isinstance(params,dict):
        return dict(answer,error={"code":-32602,"message":"Invalid params"})
    if method=="initialize":
        version=params.get("protocolVersion")
        result={"protocolVersion":version if version in VERSIONS else VERSIONS[0],
                "capabilities":{"tools":{"listChanged":False}},
                "serverInfo":{"name":"manhua-skills","version":"1.0.0"}}
    elif method=="ping":
        result={}
    elif method=="tools/list":
        result={"tools":[TOOL]}
    elif method=="tools/call" and params.get("name")==TOOL["name"]:
        try:
            result=read(params.get("arguments",{}))
        except (ValueError,KeyError,OSError,RuntimeError,TypeError,AttributeError,zipfile.BadZipFile):
            result=content("只允许读取清单内可用的 Markdown 文件和有效行范围。请先核对资料标识。",True)
    else:
        return dict(answer,error={"code":-32601,"message":"Method not found"})
    return dict(answer,result=result)

if __name__=="__main__":
    for line in sys.stdin.buffer:
        try:
            if len(line)>65536:
                raise ValueError("Frame too long")
            reply=respond(json.loads(line))
        except (ValueError,TypeError,RecursionError):
            reply={"jsonrpc":"2.0","id":None,"error":{"code":-32700,"message":"Parse error"}}
        if reply is not None:
            sys.stdout.buffer.write((json.dumps(reply,ensure_ascii=False)+"\n").encode("utf-8"))
            sys.stdout.buffer.flush()
