"""Offline tests. No calls to a live provider, no API keys, no media needed."""
from contextlib import redirect_stdout
import io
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
from types import SimpleNamespace

def put(path,obj):
    path.write_text(json.dumps(obj,ensure_ascii=False),encoding="utf-8")

def opinion(scope):
    return {"panel":"ouyang","decision":"pass","scope":scope,"reviewer":"test-judge",
            "scores":[8.0]*6+[7.5],"evidence":["fixture-"+str(i) for i in range(7)]}

class Director(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.job=Path(tmp.name)
        self.enter_mocks()

    def enter_mocks(self):
        # Deny any network-capable subprocess even if mocks go out of sync.
        lock=patch("subprocess.run",side_effect=AssertionError("unexpected subprocess"))
        lock.start()
        self.addCleanup(lock.stop)

    def job_fixture(self,kind="video",previous=False):
        job=self.job
        (job/"brief.md").write_text("本次只核门把动作",encoding="utf-8")
        reply=h.pack(job,"video" if kind=="video" else "scene","v2")
        reply.update(intent="门被推开",text="A light through the doorway.",changes="调整动作",risks="门轴")
        put(job/"reply.json",reply)
        plan=dict(project="101",author="test-writer",revision="v2",refs=["11","12"],kind=kind,prompt=reply["text"])
        if kind=="video":
            plan.update(roles=["character","scene"],entry="手在门口",exit="门开",seconds=5,previous=None)
        else:
            plan["purpose"]="scene"
        if previous:
            take=opinion("take")
            take.update(author="test-writer",revision="last-v1",viewed=True,timecode="00:03.000",out_state="左手碰到门把")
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
        review=dict(opinion("preflight"),revision="v2",node="30",digest=dg,m7="原动作不变",continuity_checked=True)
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

    def test_agentapi_delivery_mock(self):
        (self.job/"brief.md").write_text("原页只留文字提要",encoding="utf-8")
        h.pack(self.job,"shots","r1")
        done=SimpleNamespace(stdout=b"queued",stderr=b"",returncode=0)
        with patch.object(h,"api",return_value=["test-agentapi"]), \
                patch("subprocess.run",return_value=done) as proc,redirect_stdout(io.StringIO()):
            h.dispatch(self.job,"test-conversation")
            argv=proc.call_args.args[0]
            self.assertEqual(argv[:3],["test-agentapi","send-message","test-conversation"])
            self.assertNotIn("原页只留文字提要",argv[-1])
            with self.assertRaises(FileExistsError):
                h.dispatch(self.job,"test-conversation")
            self.assertEqual(proc.call_count,1)
            self.assertFalse((self.job/"reply.json").exists())

    def test_no_auto_delivery_and_no_stale_reply(self):
        (self.job/"brief.md").write_text("原稿",encoding="utf-8")
        task=h.pack(self.job,"script","r1")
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
            episode.run(record)
            episode.run(SimpleNamespace(root=root,source=src,op="init"))
            self.assertEqual(h.read(root/"episode.json")["next"],3)

    def test_routes(self):
        self.assertIn("ouyang-styleboard-previs",routes.STAGES["assets"])
        for stage in ("story","shots","assets","shoot","cut","review","jury"):
            self.assertIn("ouyang-anti-inertia-breaker",routes.STAGES[stage])

if __name__=="__main__":
    unittest.main()
