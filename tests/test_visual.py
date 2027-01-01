"""Synthetic fixtures only. No real projects, accounts, media libraries or network."""
import base64
import importlib.util
import json
from pathlib import Path
from unittest.mock import patch
import shutil
import sys
import tempfile
import unittest

S=Path(__file__).resolve().parents[1]/"manhua-director"/"scripts"
sys.path.insert(0,str(S))
import skill_rules as skills
import visual_review as vis

class LocalFiles(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.job=Path(tmp.name).resolve()

    def save(self,name,obj):
        (self.job/name).write_text(json.dumps(obj),encoding="utf8")

    def test_revoke_and_pin(self):
        tool=self.job/"skill_reader.py"
        shutil.copyfile(S.parents[1]/"studio-collab/scripts/skill_reader.py",tool)
        key="manhua-director"
        doc=self.job/"SKILL.md"
        doc.write_text("first line\nsecond line",encoding="utf8")
        allowed={key:dict(path=str(self.job),files={"SKILL.md":skills.fingerprint(doc.read_text())})}
        self.save("catalog.json",allowed)
        spec=importlib.util.spec_from_file_location("fixture_reader",tool)
        reader=importlib.util.module_from_spec(spec)
        spec.loader.exec_module(reader)
        def call(**kw):
            return reader.respond(dict(id=1,method="tools/call",
                params=dict(name="read_manhua_skills",arguments=kw)))["result"]
        result=call(documents=[key],line_count=1)["content"][0]["text"]
        self.assertIn("first line",result)
        self.assertNotIn("second line",result)
        self.assertNotIn(str(self.job),result)
        for bad in [dict(documents=["../SKILL.md"]),dict(documents=["unknown"]),
                    dict(documents=[key],command="invalid"),dict(documents=[key],start_line=False)]:
            self.assertTrue(call(**bad)["isError"])
        self.save("catalog.json",{})
        self.assertTrue(call(documents=[key])["isError"])
        self.save("catalog.json",allowed)
        doc.write_text("changed",encoding="utf8")
        self.assertTrue(call(documents=[key])["isError"])
        log=(self.job/"reads.jsonl").read_text(encoding="utf8")
        self.assertEqual(len(log.splitlines()),1)
        self.assertNotIn("first line",log)
        self.assertNotIn(str(self.job),log)

    @unittest.skipUnless(importlib.util.find_spec("PIL"),"Optional Pillow validation")
    def test_image_integrity_and_provenance(self):
        (self.job/"visual").mkdir()
        ref=self.job/"visual/R01.png"
        # Fixed one-pixel PNG test vector.
        ref.write_bytes(base64.b64decode(
            "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNk+A8AAQUBAScY42YAAAAASUVORK5CYII="))
        entry=dict(file=ref.name,source="local",focus="edge",origin="private-page-number")
        def load(mode):
            self.save("visual.json",dict(mode=mode,target="light",benchmark="specified board",files=[entry]))
            return vis.manifest(self.job)
        visual=load("manhwa")
        self.assertNotIn("private-page-number",json.dumps(visual))
        for mode in ("work","mixed","skill"):
            with self.assertRaises(ValueError):
                load(mode)
        entry["source"]="mj"
        with self.assertRaises(ValueError):
            load("manhwa")
        entry["reason"]="missing angle"
        self.assertNotIn("missing angle",json.dumps(load("manhwa")))
        entry.update(source="web",origin="https://example.invalid/episode")
        locked=load("work")
        vis.verify_job(self.job,dict(visual=locked))
        with self.assertRaises(ValueError):
            vis.verify_job(self.job,{})
        entry.update(origin="https://example.invalid/other")
        load("work")
        with self.assertRaises(ValueError):
            vis.verify_job(self.job,dict(visual=locked))
        ref.write_bytes(b"invalid")
        with self.assertRaises(ValueError):
            load("work")
        ref.unlink()
        with self.assertRaises(ValueError):
            load("work")

    def test_no_benchmark_means_no_reference_lookup(self):
        entry=dict(file="R01.png",origin="fixture",focus="detail")
        with patch.object(vis,"digest",side_effect=AssertionError("no image access")):
            for mode,source in [("skill","local"),("manhwa","local"),("supplied","user"),
                                ("mixed","web"),("work","web"),("manhwa","mj")]:
                self.save("visual.json",dict(mode=mode,target="style",files=[dict(entry,source=source)]))
                with self.assertRaisesRegex(ValueError,"对标"):
                    vis.manifest(self.job)

    def test_skill_only_accepts_original_constraints_and_candidate(self):
        files=[dict(file="R01.png",source="constraint",origin="original",focus="face"),
               dict(file="A01.png",source="candidate",origin="draft",focus="light")]
        self.save("visual.json",dict(target="style",korean=True,files=files))
        with patch.object(vis,"digest",side_effect=lambda job,name:name):
            visual=vis.manifest(self.job)
        self.assertEqual(visual["mode"],"skill")
        self.assertTrue(set(vis.KOREAN)<=set(vis.extra(visual)))
        self.assertTrue(vis.has_output(visual))

    def test_named_reference_stays_private(self):
        entry=dict(file="R01.png",source="user",origin="provided",focus="fabric")
        self.save("visual.json",dict(mode="supplied",target="detail",benchmark="private design",files=[entry]))
        with patch.object(vis,"digest",return_value="fixture"):
            visual=vis.manifest(self.job)
        self.assertNotIn("private design",json.dumps(visual))
        self.assertNotIn("private design"," ".join(vis.directions(visual,"gemini")))

    def test_candidate_cannot_be_a_reference(self):
        v={"files":[dict(sha="fixture")]}
        with self.assertRaises(ValueError):
            skills.candidate_id("fixture",v,v)
        for path in ["../R01.png","R01.exe","raw-name.jpg","R01.png:other"]:
            with self.assertRaises(ValueError):
                vis.digest(self.job,path)
