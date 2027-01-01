"""Offline tests. No calls to a live provider, no API keys, no media needed."""
from contextlib import redirect_stdout
import io
from datetime import datetime,timezone,timedelta
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch
from uuid import uuid4

S=Path(__file__).resolve().parents[1]/"manhua-director"/"scripts"
sys.path.insert(0,str(S))
import handoff as h
import release as rel
import updream_plan as up
import episode
import routes
import film_gate as gate
import skill_rules as skills
from types import SimpleNamespace

def put(path,obj):
    path.write_text(json.dumps(obj,ensure_ascii=False),encoding="utf-8")

def opinion(scope,panel="codex"):
    return {"panel":panel,"decision":"pass","scope":scope,"reviewer":"test-judge",
            "scores":[8.0]*6+[7.5],"evidence":["fixture-"+str(i) for i in range(7)]}

class Director(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.job=Path(tmp.name)
        self.enter_mocks()
        logs=patch.object(gate,"READS",self.job/"reads.jsonl")
        logs.start()
        self.addCleanup(logs.stop)
        self.read_batches={}
        for mock in [patch.object(routes,"paths",return_value={}),
                     patch.object(skills,"source",side_effect=lambda k,f: "Test clause for "+k+" with details.")]:
            mock.start()
            self.addCleanup(mock.stop)

    def packet(self,stage,v=1,item="S01"):
        packet=skills.template(item,stage,v)
        for key,entry in packet["clauses"].items():
            entry["quote"]="Test clause for "+key
        return packet

    def proof(self,packet,actor):
        record=skills.proof_template(packet,actor)
        record["applied"]={key:f"{actor} shot S01: evidence {i}" for i,key in enumerate(packet["clauses"])}
        if actor=="claude":
            ident=record["skill_id"]
            if ident not in self.read_batches:
                batch=uuid4().hex[:16]
                docs=[dict(id=k,version=e["hash"],first=1,last=1) for k,e in packet["clauses"].items()]
                with gate.READS.open("a",encoding="utf8") as f:
                    f.write(json.dumps(dict(receipt=batch,utc=datetime.now(timezone.utc).isoformat(),documents=docs))+"\n")
                self.read_batches[ident]=batch
            record["read_receipts"]=[self.read_batches[ident]]
        return record

    def event(self,db,stage,action,actor,item="S01"):
        v=gate.run(db,item,stage)["v"]+int(action=="make")
        rules=self.packet(stage,min(3,max(1,v)),item)
        proof=self.proof(rules,actor) if actor in skills.MODELS and action in ("pass","revise","deliver") else None
        if stage=="image" and action in ("deliver","review","pass","revise"):
            sample={"files":[{"file":"A01.png","sha":"fixture"}]}
            if proof is not None:
                proof.update(candidate_id=skills.candidate_id(proof["skill_id"],None,sample),
                             candidates={"A01":dict(area="door",observed="closed",use=actor+" compare")})
            with patch.object(skills.vis,"manifest",return_value=sample):
                return gate.run(db,item,stage,action,actor,"fixture",rules=rules,proof=proof,job=self.job)
        return gate.run(db,item,stage,action,actor,"fixture",rules=rules,proof=proof)


    def enter_mocks(self):
        # Deny any network-capable subprocess even if mocks go out of sync.
        lock=patch("subprocess.run",side_effect=AssertionError("unexpected subprocess"))
        lock.start()
        self.addCleanup(lock.stop)

    def job_fixture(self,kind="video",previous=False,attempt=1,prompt_version=1):
        job=self.job
        put(job/"episode.json",{"next":7})
        (job/"work").mkdir()
        self.db=job/"work"/"film-gate.sqlite3"
        def advance(stage,v,done):
            maker,reviewer=gate.ROLES[stage]
            def action(a,name):
                return self.event(self.db,stage,a,name)
            for n in range(1,v+1):
                if n==3 and stage in gate.PAID_MEDIA:
                    action("allow-third","human")
                action("make",maker)
                if n==v and not done:
                    break
                action("deliver",maker)
                if n==3:
                    action("pass","human")
                else:
                    action("review",reviewer)
                    action("pass" if n==v else "revise",reviewer)
        advance(kind+"-prompt",prompt_version,True)
        advance(kind,attempt,False)
        (job/"brief.md").write_text("本次只核门把动作",encoding="utf-8")
        revision=f"S01-v{prompt_version}"
        packet=self.packet(kind+"-prompt",prompt_version)
        put(job/"rules.json",packet)
        reply=h.pack(job,"video" if kind=="video" else "scene",revision)
        reply.update(self.proof(packet,"gemini"))
        reply.update(intent="门被推开",text="A light through the doorway.",changes="调整动作",risks="门轴")
        put(job/"reply.json",reply)
        plan=dict(project="101",item="S01",attempt=attempt,prompt_version=prompt_version,author="test-writer",revision=revision,refs=["11","12"],kind=kind,prompt=reply["text"])
        if kind=="video":
            plan.update(roles=["character","scene"],entry="手在门口",exit="门开",seconds=5,previous=None)
        else:
            plan["purpose"]="scene"
        if previous:
            for action,actor in [("make","gemini"),("deliver","gemini"),("review","codex"),("pass","codex")]:
                self.event(self.db,"video",action,actor,"S00")
            take=dict(opinion("take"),item="S00")
            take.update(self.proof(self.packet("video",1,"S00"),"codex"))
            take.update(author="test-writer",attempt=1,revision="last-v1",viewed=True,timecode="00:03.000",out_state="左手碰到门把")
            put(job/"take.json",take)
            plan.update(previous="take.json",previous_revision=take["revision"],previous_state=take["out_state"])
        put(job/"plan.json",plan)
        model={"value":"kling-v4-5" if kind=="video" else "seedream-5.5","durations":[4,5]}
        nodes=[dict(id=x,node_type="image",cover_url="https://test.invalid/"+x,x=i*20,y=0,width=10,height=10)
               for i,x in enumerate(plan["refs"])]
        links=[dict(from_node_id=x,to_node_id="30",is_reference=True) for x in plan["refs"]]
        self.canvas={"project_id":"101","nodes":nodes,"connections":links}
        cfg,params=up.inputs(plan,self.canvas,model)
        nodes.append(dict(id="30",node_type=kind,model_name=model["value"],prompt=plan["prompt"],
                          node_config=cfg,x=50,y=0,width=30,height=20))
        dg=up.fingerprint(plan,params,up.editorial(job,plan))
        ticket=dict(node="30",model=model["value"],digest=dg)
        panel="human" if prompt_version==3 else gate.ROLES[kind+"-prompt"][1]
        review=dict(opinion("preflight",panel),revision=revision,node="30",digest=dg,m7="原动作不变",continuity_checked=True)
        if panel=="human":
            review["skill_id"]=skills.fingerprint(packet)
        else:
            review.update(self.proof(packet,panel))
        budget=dict(authorized=True,basis="fixture",digest=dg,node="30",cost=2,remaining=2,
                    inputs_checked=True,history_clear=True)
        for key,data in [("review",review),("execution",budget),("checked",ticket),("params",params),
                         ("config",cfg),("fingerprint",dg)]:
            put(job/(key+".json"),data)
        (job/"key.txt").write_text(str(uuid4()),encoding="utf-8")
        for name,data in [("model",model),("fetch",self.canvas)]:
            p=patch.object(rel,name,return_value=data)
            p.start()
            self.addCleanup(p.stop)

    def change(self,file,**changes):
        path=self.job/(file+".json")
        obj=h.read(path)
        obj.update(changes)
        put(path,obj)

    def test_video_dry_run(self):
        self.job_fixture()
        self.assertEqual(rel.preflight(self.job)[0]["kind"],"video")
        self.assertFalse((self.job/"submitted.json").exists())

    def test_only_two_kinds_of_asset(self):
        self.job_fixture("image")
        self.assertEqual(rel.preflight(self.job)[0]["purpose"],"scene")
        self.change("plan",purpose="keyframe")
        with self.assertRaisesRegex(ValueError,"人物图"):
            rel.preflight(self.job)

    def test_tech_check_alone_is_not_approval(self):
        self.job_fixture()
        (self.job/"review.json").unlink()
        with self.assertRaises(FileNotFoundError):
            rel.preflight(self.job)

    def test_judge_and_business_rules(self):
        self.job_fixture()
        for file,change in [
            ("review",dict(scores=[10]*6+[7.49])),("review",dict(decision="pending")),
            ("review",dict(reviewer="TEST-WRITER")),("review",dict(digest="old")),
            ("review",dict(evidence=[])),("review",dict(continuity_checked=False)),
            ("execution",dict(authorized=False)),("execution",dict(remaining=1)),
            ("execution",dict(history_clear=False)),("execution",dict(inputs_checked=False)),
            ("plan",dict(prompt="unreviewed")),("plan",dict(refs=["12","11"])),
            ("plan",dict(roles=["character","storyboard"])),("reply",dict(revision="v1"))]:
            with self.subTest(file=file,change=change):
                path=self.job/(file+".json")
                was=path.read_bytes()
                self.change(file,**change)
                with self.assertRaises(ValueError):
                    rel.preflight(self.job)
                path.write_bytes(was)

    def test_live_drift(self):
        self.job_fixture()
        out=self.canvas["nodes"][-1]
        out["node_config"]["ref_images"].reverse()
        with self.assertRaises(ValueError):
            rel.preflight(self.job)
        out["node_config"]["ref_images"].reverse()
        out["node_config"]["resolution"]="1080p"
        with self.assertRaises(ValueError):
            rel.preflight(self.job)
        out["node_config"]["resolution"]="480p"
        self.canvas["connections"].pop()
        with self.assertRaises(ValueError):
            rel.preflight(self.job)

    def test_take_and_actual_exit(self):
        self.job_fixture(previous=True)
        rel.preflight(self.job)
        self.change("take",viewed=False)
        with self.assertRaisesRegex(ValueError,"实片"):
            rel.preflight(self.job)
        self.change("take",viewed=True,out_state="突然变成右手")
        with self.assertRaisesRegex(ValueError,"接戏"):
            rel.preflight(self.job)

    def test_single_submission_mock(self):
        self.job_fixture()
        with patch.object(rel,"cli",side_effect=[{"credits":{"balance_credits":10}},{"task_id":"fixture"}]) as cli:
            with redirect_stdout(io.StringIO()):
                rel.execute(self.job)
            with self.assertRaises(ValueError):
                rel.execute(self.job)
            self.assertEqual(cli.call_count,2)
            self.assertEqual(cli.call_args.args[0][:3],["node","generate","30"])
            self.assertTrue((self.job/"receipt.json").exists())

    def test_timeout_leaves_no_retry(self):
        self.job_fixture()
        with patch.object(rel,"cli",side_effect=[{"credits":{"balance_credits":10}},OSError("timeout")]):
            with self.assertRaises(OSError):
                rel.execute(self.job)
            with self.assertRaisesRegex(ValueError,"重复"):
                rel.preflight(self.job)

    def test_handoff(self):
        self.job_fixture()
        self.assertEqual(h.collect(self.job)["stage"],"video")
        (self.job/"brief.md").write_text("changed",encoding="utf-8")
        with self.assertRaises(ValueError):
            h.collect(self.job)

    def draft_setup(self):
        put(self.job/"episode.json",{"next":3})
        (self.job/"work").mkdir()
        self.db=self.job/"work"/"film-gate.sqlite3"
        self.event(self.db,"image-prompt","make","gemini")
        put(self.job/"rules.json",self.packet("image-prompt"))

    def test_cast_checks_wrong_stage_and_cross_folder(self):
        self.draft_setup()
        with patch.object(h,"cast_path",return_value=Path("cast.py")), patch("subprocess.run") as proc:
            for i,stage,revision in [(0,"scene","S01-v2"),(1,"shots","S01-v1"),(2,"video","S01-v1")]:
                folder=self.job/str(i)
                folder.mkdir()
                (folder/"brief.md").write_text("test",encoding="utf-8")
                put(folder/"rules.json",self.packet("image-prompt"))
                with self.assertRaises(ValueError):
                    h.pack(folder,stage,revision)
            proc.assert_not_called()
            for i in range(2):
                folder=self.job/f"new{i}"
                folder.mkdir()
                (folder/"brief.md").write_text(f"test{i}",encoding="utf-8")
                put(folder/"rules.json",self.packet("image-prompt"))
                header=h.pack(folder,"scene","S01-v1")
                if i==0:
                    gate.reserve_draft(folder,"s01",header)
                else:
                    with self.assertRaisesRegex(ValueError,"重复"):
                        h.cast(folder,"S01")
            proc.assert_not_called()
            self.assertEqual(gate.run(self.db,"s01","image-prompt")["v"],1)

    def test_no_auto_delivery_and_no_stale_reply(self):
        (self.job/"brief.md").write_text("原稿",encoding="utf-8")
        put(self.job/"rules.json",self.packet("story"))
        task=h.pack(self.job,"script","S01-v1")
        self.assertFalse((self.job/"dispatch.started").exists())
        put(self.job/"reply.json",dict(task,request="other",intent="x",text="x",risks="x",changes="x"))
        with self.assertRaises(ValueError):
            h.collect(self.job)

    def test_init_and_score_gate(self):
        src=self.job/"src"
        src.mkdir()
        for name in ("p10.jpg","p2.jpg"):
            (src/name).write_text("sample",encoding="utf-8")
        root=self.job/"out"
        with redirect_stdout(io.StringIO()):
            episode.run(SimpleNamespace(root=root,source=src,op="init"))
            self.assertTrue((root/"STORY.md").exists())
            self.assertTrue((root/"06_人物与场景").is_dir())
            self.assertEqual(h.read(root/"episode.json")["inputs"][0][0],"p2.jpg")
            record=SimpleNamespace(root=root,op="record",step=1,evidence=root/"STORY.md",scores=None)
            episode.run(record)
            record.step=2
            with self.assertRaises(ValueError):
                episode.run(record)
            record.scores=[8]*7
            with self.assertRaisesRegex(ValueError,"item"):
                episode.run(record)
            record.item=["S01"]
            for a,actor in [("make","gemini"),("deliver","gemini"),("review","codex"),("pass","codex")]:
                self.event(root/"work"/"film-gate.sqlite3","story",a,actor)
            episode.run(record)
            episode.run(SimpleNamespace(root=root,source=src,op="init"))
            self.assertEqual(h.read(root/"episode.json")["next"],3)

    def test_skill_sources_required_for_both_roles(self):
        self.assertEqual(set(skills.ROUTE),set(gate.ROLES))
        db=self.job/"log.db"
        for stage,(maker,reviewer) in gate.ROLES.items():
            with self.assertRaisesRegex(ValueError,"Skill"):
                gate.run(db,"S01",stage,"make",maker,"fixture")
            for key in [skills.DIRECTOR,skills.required(stage)[1],skills.required(stage)[-1]]:
                data=self.packet(stage)
                del data["clauses"][key]
                with self.assertRaisesRegex(ValueError,"Skill"):
                    gate.run(db,"S01",stage,"make",maker,"fixture",rules=data)
            self.event(db,stage,"make",maker)
            self.event(db,stage,"deliver",maker)
            with self.assertRaisesRegex(ValueError,"Skill"):
                gate.run(db,"S01",stage,"review",reviewer,"fixture")
            self.assertEqual(gate.run(db,"S01",stage)["reviews"],0)

    def test_wrong_version_fabricated_or_different_quote(self):
        self.draft_setup()
        self.event(self.db,"image-prompt","deliver","gemini")
        for value in ("","not present","Test clause"):
            packet=self.packet("image-prompt")
            packet["clauses"][skills.DIRECTOR]["quote"]=value
            with self.assertRaisesRegex(ValueError,"Skill"):
                gate.run(self.db,"S01","image-prompt","review","claude","test",rules=packet)
        with self.assertRaisesRegex(ValueError,"Skill"):
            gate.run(self.db,"S01","image-prompt","review","claude","test",rules=self.packet("image-prompt",2))

    def test_no_evidence_and_maker_copy_are_blocked(self):
        self.draft_setup()
        stage="image-prompt"
        with self.assertRaisesRegex(ValueError,"Skill"):
            gate.run(self.db,"S01",stage,"deliver","gemini","done")
        self.event(self.db,stage,"deliver","gemini")
        self.event(self.db,stage,"review","claude")
        packet=self.packet(stage)
        copy=self.proof(packet,"gemini")
        judge=self.proof(packet,"claude")
        for bad in [None,copy,dict(judge,applied=copy["applied"]),dict(judge,applied={}),dict(judge,skill_id="stale"),
                    dict(judge,applied=dict.fromkeys(judge["applied"],"All good."))]:
            with self.assertRaises(ValueError):
                gate.run(self.db,"S01",stage,"pass","claude","done",proof=bad)
        self.event(self.db,stage,"pass","claude")

    def test_missing_wrong_or_early_receipt(self):
        self.draft_setup()
        stage="image-prompt"
        self.event(self.db,stage,"deliver","gemini")
        packet=self.packet(stage)
        early=self.proof(packet,"claude")
        self.event(self.db,stage,"review","claude")
        for bad in (early,dict(early,read_receipts=[]),dict(early,read_receipts=["0"*16])):
            with self.assertRaisesRegex(ValueError,"回执"):
                gate.run(self.db,"S01",stage,"pass","claude","fixture",proof=bad)
        self.read_batches.clear()
        valid=self.proof(packet,"claude")
        events=gate.READS.read_text(encoding="utf8").splitlines()
        for field,value in [("version","stale"),("first",2),("id","missing")]:
            last=json.loads(events[-1])
            last["documents"][0][field]=value
            put(gate.READS,last)
            with self.assertRaisesRegex(ValueError,"回执"):
                gate.run(self.db,"S01",stage,"pass","claude","fixture",proof=valid)
        gate.READS.write_text(events[-1],encoding="utf8")
        self.assertEqual(gate.run(self.db,"S01",stage,"pass","claude","fixture",proof=valid)["state"],"approved")

    def test_paid_non_media_needs_explicit_third_approval(self):
        db=self.job/"test-gate.db"
        gate.run(db,"S01","story","make","gemini","fixture",rules=self.packet("story"),paid=True)
        for i in range(2):
            if i:
                self.event(db,"story","make","gemini")
            self.event(db,"story","deliver","gemini")
            self.event(db,"story","review","codex")
            self.event(db,"story","revise","codex")
        with self.assertRaises(ValueError):
            self.event(db,"story","make","gemini")
        self.event(db,"story","allow-third","human")
        self.assertEqual(self.event(db,"story","make","gemini")["v"],3)

    def test_candidate_replacement(self):
        db=self.job/"ledger.db"
        self.event(db,"image","make","gemini")
        self.event(db,"image","deliver","gemini")
        changed={"files":[{"file":"A01.png","sha":"different"}]}
        with patch.object(skills.vis,"manifest",return_value=changed), self.assertRaisesRegex(ValueError,"实物"):
            gate.run(db,"S01","image","review","claude","fixture",rules=self.packet("image"),job=self.job)

    def test_visual_prompt_needs_each_observation_and_hidden_provenance(self):
        v=dict(mode="manhwa",target="face",files=[
            dict(file="R01.png",source="local",focus="eye",sha="r"),
            dict(file="R02.jpg",source="mj",focus="side light",sha="s")])
        packet=skills.template("S01","image-prompt",1,visual=v)
        for k,c in packet["clauses"].items():
            c["quote"]="Test clause for "+k
        self.assertTrue(set(skills.vis.KOREAN)<=set(packet["clauses"]))
        put(self.job/"rules.json",packet)
        (self.job/"brief.md").write_text("fixture",encoding="utf8")
        with patch.object(skills.vis,"manifest",return_value=v):
            head=h.pack(self.job,"scene","S01-v1")
            self.assertIn("visual/R01.png",(self.job/"request.md").read_text(encoding="utf8"))
            reply=dict(head,text="scene",intent="a",risks="a",changes="a")
            reply.update(self.proof(packet,"gemini"))
            for keys in ([],["R01"],["R01","R02"]):
                reply["images"]={k:dict(area="chin",observed="dark",use="line 3") for k in keys}
                put(self.job/"reply.json",reply)
                with self.assertRaises(ValueError):
                    h.collect(self.job)
            reply["images"]["R02"]["use"]="line 5"
            put(self.job/"reply.json",reply)
            self.assertEqual(h.collect(self.job),reply)
        with patch.object(skills.vis,"manifest",return_value=dict(v,target="other")), self.assertRaises(ValueError):
            h.collect(self.job)
        del packet["clauses"][skills.vis.KOREAN[0]]
        with self.assertRaises(ValueError):
            skills.verify(packet,"S01","image-prompt",1)

    def test_cast_includes_real_rules_and_no_bare_reply(self):
        self.draft_setup()
        (self.job/"brief.md").write_text("fixture",encoding="utf-8")
        head=h.pack(self.job,"scene","S01-v1")
        body=(self.job/"request.md").read_text(encoding="utf-8")
        for key in skills.required("image-prompt"):
            self.assertIn("Test clause for "+key,body)
        put(self.job/"reply.json",dict(head,intent="x",changes="x",risks="x",text="text"))
        with self.assertRaisesRegex(ValueError,"Skill"):
            h.collect(self.job)

    def test_paid_release_rechecks_skill_versions(self):
        self.job_fixture()
        with patch.object(skills,"source",return_value="Skill source changed"):
            with self.assertRaisesRegex(ValueError,"Skill"):
                rel.execute(self.job)
        self.assertFalse((self.job/"submitted.json").exists())

    def test_shared_excerpts_no_self_review_leak(self):
        packet=self.packet("image-prompt")
        maker=skills.directions(packet,"gemini")
        audit=skills.directions(packet,"claude",True)
        for entry in packet["clauses"].values():
            self.assertIn(entry["quote"],maker)
            self.assertIn(entry["quote"],audit)
        self.assertIn(skills.fingerprint(packet),audit)
        self.assertNotIn(skills.MODELS["gemini"],audit)
        self.assertIn(skills.MODELS["claude"],audit)
        self.assertNotIn(skills.MODELS["claude"],maker)

    def test_old_drafts_readable_but_cannot_be_dispatched(self):
        self.draft_setup()
        (self.job/"brief.md").write_text("fixture",encoding="utf-8")
        header,body=h.message(self.job,"scene","S01-v1",2)
        put(self.job/"handoff.json",header)
        (self.job/"request.md").write_text(body,encoding="utf-8")
        with self.assertRaisesRegex(ValueError,"旧稿"):
            h.cast(self.job,"S01")
        put(self.job/"reply.json",dict(header,text="old",intent="x",changes="x",risks="x"))
        self.assertEqual(h.collect(self.job)["text"],"old")
        with self.assertRaisesRegex(ValueError,"旧稿"):
            up.editorial(self.job,{"kind":"image"})

    def test_revision_cannot_reuse_old_skill_evidence(self):
        db=self.job/"log.db"
        for action,who in [("make","gemini"),("deliver","gemini"),("review","codex"),
                           ("revise","codex"),("make","gemini")]:
            self.event(db,"story",action,who)
        old=self.proof(self.packet("story"),"gemini")
        with self.assertRaisesRegex(ValueError,"Skill"):
            gate.run(db,"S01","story","deliver","gemini","fixture",proof=old)
        self.assertEqual(gate.run(db,"S01","story")["state"],"making")

    def test_previous_take_must_match_actual_skill_approval(self):
        self.job_fixture(previous=True)
        self.change("take",skill_id="obsolete")
        with self.assertRaisesRegex(ValueError,"Skill"):
            rel.preflight(self.job)

    def test_review_must_match_actual_skill_approval(self):
        self.job_fixture()
        applied=h.read(self.job/"review.json")["applied"]
        applied[skills.DIRECTOR]="different evidence from another record"
        self.change("review",applied=applied)
        with self.assertRaisesRegex(ValueError,"Skill"):
            rel.preflight(self.job)

    def test_no_old_approval_for_script_or_blind_screening(self):
        (self.job/"work").mkdir()
        db=self.job/"work"/"film-gate.sqlite3"
        proof=self.job/"test.md"
        proof.write_text("fixture",encoding="utf-8")
        for step,prior,stage in [(4,2,"story"),(12,10,"edit")]:
            maker,reviewer=gate.ROLES[stage]
            for action,name in [("make",maker),("deliver",maker),("review",reviewer),("pass",reviewer)]:
                self.event(db,stage,action,name)
            old=gate.verify_record(self.job,stage,"S01")
            put(self.job/"episode.json",{"next":step,"history":[{"step":prior,"skills":[old]}]})
            record=SimpleNamespace(root=self.job,op="record",step=step,evidence=proof,scores=[9]*7,item=["S01"])
            with self.assertRaisesRegex(ValueError,"复用"):
                episode.run(record)

    def test_routes(self):
        self.assertIn("ouyang-styleboard-previs",routes.STAGES["assets"])
        for stage in ("story","shots","assets","shoot","cut","review","jury"):
            self.assertIn("ouyang-anti-inertia-breaker",routes.STAGES[stage])

    def test_image_goes_to_claude(self):
        self.job_fixture("image")
        for panel in ("codex","gemini","ouyang"):
            self.change("review",panel=panel)
            with self.assertRaisesRegex(ValueError,"claude"):
                rel.preflight(self.job)

    def test_credit_gate(self):
        self.job_fixture(attempt=3)
        with self.assertRaisesRegex(ValueError,"第三轮"):
            rel.execute(self.job)
        t=h.read(self.job/"checked.json")
        now=datetime.now(timezone.utc)
        approval=dict(approved=True,by="human",digest=t["digest"],node=t["node"],cost=2,
                      basis="user confirmed fixture",confirmed_at=now.isoformat())
        for change in [dict(node="99"),dict(digest="old"),dict(by="codex"),dict(cost=1),dict(basis=""),dict(confirmed_at=""),
                       dict(confirmed_at="never"),dict(approved=False,basis="NO"),dict(confirmed_at=now.replace(tzinfo=None).isoformat()),
                       dict(confirmed_at=(now+timedelta(days=1)).isoformat()),dict(confirmed_at=(now-timedelta(days=1)).isoformat())]:
            self.change("execution",third_credit_approval={**approval,**change})
            with self.assertRaisesRegex(ValueError,"第三轮"):
                rel.preflight(self.job)
        self.change("execution",third_credit_approval=approval)
        rel.preflight(self.job)
        self.assertFalse((self.job/"submitted.json").exists())

    def test_third_prompt_must_be_confirmed_before_paid_use(self):
        self.job_fixture(prompt_version=3)
        with self.assertRaisesRegex(ValueError,"第三轮"):
            rel.preflight(self.job)
        self.change("review",panel="codex")
        with self.assertRaisesRegex(ValueError,"human"):
            rel.preflight(self.job)

    def test_reopen_retains_history_and_limits(self):
        db=self.job/"work.db"
        def action(a,who):
            return self.event(db,"video",a,who)
        for v in (1,2):
            self.assertEqual(action("make","gemini")["v"],v)
            action("deliver","gemini")
            action("review","codex")
            action("pass","codex")
            with self.assertRaises(ValueError):
                action("reopen","gemini")
            self.assertEqual(action("reopen","codex")["reviews"],v)
        with self.assertRaises(ValueError):
            action("make","gemini")
        action("allow-third","human")
        self.assertEqual(action("make","gemini")["v"],3)
        action("deliver","gemini")
        action("pass","human")
        with self.assertRaises(ValueError):
            action("reopen","codex")

    def test_cost_change_during_balance_check(self):
        self.job_fixture()
        def change_quote(args):
            self.change("execution",cost=1)
            return {"credits":{"balance_credits":10}}
        with patch.object(rel,"cli",side_effect=change_quote) as cli:
            with self.assertRaisesRegex(ValueError,"费用变动"):
                rel.execute(self.job)
            self.assertEqual(cli.call_count,1)
            self.assertFalse((self.job/"submitted.json").exists())

    def test_prompt_version_matches_reply(self):
        self.job_fixture()
        plan=h.read(self.job/"plan.json")
        with self.assertRaisesRegex(ValueError,"prompt_version"):
            up.editorial(self.job,dict(plan,prompt_version=2))

    def test_no_cross_job_retry(self):
        self.job_fixture()
        plan=h.read(self.job/"plan.json")
        gate.check_job(self.job,plan,reserve=True)
        other=self.job/"another-folder"
        other.mkdir()
        with self.assertRaisesRegex(ValueError,"重复"):
            gate.check_job(other,plan)
        for version in (0,True,2,4):
            with self.assertRaises(ValueError):
                gate.check_job(other,dict(plan,attempt=version))

    def test_rounds_and_separation(self):
        db=self.job/"work.db"
        for stage,(maker,reviewer) in gate.ROLES.items():
            self.assertNotEqual(maker,reviewer)
            def action(a,name):
                return self.event(db,stage,a,name)
            for n in (1,2):
                action("make",maker)
                action("deliver",maker)
                with self.assertRaises(ValueError):
                    action("review",maker)
                action("review",reviewer)
                action("revise",reviewer)
            if stage in gate.PAID_MEDIA:
                with self.assertRaises(ValueError):
                    action("make",maker)
                action("allow-third","human")
            action("make",maker)
            self.assertEqual(action("deliver",maker)["state"],"final-human")
            for a,name in [("make",maker),("review",reviewer),("pass",reviewer)]:
                with self.assertRaises(ValueError):
                    action(a,name)
            self.assertEqual(action("pass","human")["state"],"approved")

    def test_cast_text_roundtrip(self):
        self.draft_setup()
        (self.job/"brief.md").write_text("只写一段文字",encoding="utf-8")
        head=h.pack(self.job,"scene","S01-v1")
        reply=dict(head,intent="灯",text="一盏灯",changes="初稿",risks="待看图")
        reply.update(self.proof(self.packet("image-prompt"),"gemini"))
        stdout=(json.dumps(reply)+"\n\n[接下来] 待审\n[会话 ID：antigravity:demo-01]").encode()
        with patch.object(h,"cast_path",return_value=Path("cast.py")), \
             patch("subprocess.run",return_value=SimpleNamespace(stdout=stdout,stderr=b"",returncode=0)) as proc, redirect_stdout(io.StringIO()):
            h.cast(self.job,"S01","antigravity:demo-01")
            cmd=proc.call_args.args[0]
            self.assertIn("gemini-4-neon-high",cmd)
            self.assertIn("antigravity:demo-01",cmd)
            self.assertEqual(h.collect(self.job),reply)
            self.assertEqual(h.read(self.job/"dispatch.log")["session"],"antigravity:demo-01")
            with self.assertRaises(ValueError):
                h.cast(self.job,"S01")
            self.assertEqual(proc.call_count,1)
            with self.assertRaises(ValueError):
                h.decode_cast(json.dumps(dict(reply,revision="stale")),head)

    def test_cast_failure_is_not_approval(self):
        self.draft_setup()
        (self.job/"brief.md").write_text("场景",encoding="utf-8")
        h.pack(self.job,"scene","S01-v1")
        with patch.object(h,"cast_path",return_value=Path("cast.py")), \
             patch("subprocess.run",return_value=SimpleNamespace(stdout=b"",stderr=b"timeout FAKE_TEST_TOKEN",returncode=2)) as proc:
            with self.assertRaises(ValueError):
                h.cast(self.job,"S01")
            self.assertEqual(h.read(self.job/"dispatch.log"),{"returncode":2,"session":None})
            with self.assertRaises(ValueError):
                h.cast(self.job,"S01")
            self.assertFalse((self.job/"reply.json").exists())
            self.assertEqual(proc.call_count,1)

if __name__=="__main__":
    unittest.main()
