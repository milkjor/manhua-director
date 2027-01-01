"""Contract tests with the two skills installed independently or together."""
from pathlib import Path
import json
import shutil
import subprocess
import sys
import tempfile
import unittest

BASE=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(BASE/"manhua-director/scripts"))
import shared
import film_gate
import skill_rules

class Modules(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root=Path(temp.name)

    def cli(self,*args):
        return subprocess.run([sys.executable,"-B","-X","utf8",*args],cwd=self.root,
                              capture_output=True,encoding="utf8",timeout=15)

    def test_collaboration_can_run_alone(self):
        shutil.copytree(BASE/"studio-collab",self.root/"studio-collab")
        result=self.cli("studio-collab/scripts/coordination.py","technical")
        self.assertEqual(result.returncode,0,result.stderr)
        pair=json.loads(result.stdout)
        self.assertEqual([pair["maker"],pair["reviewer"]],["codex","gemini"])

    def test_director_lazy_loads_collaboration(self):
        shutil.copytree(BASE/"manhua-director",self.root/"manhua-director")
        result=self.cli("manhua-director/scripts/episode.py","--help")
        self.assertEqual(result.returncode,0,result.stderr)
        result=self.cli("manhua-director/scripts/routes.py","--help")
        self.assertEqual(result.returncode,0,result.stderr)
        result=self.cli("manhua-director/scripts/film_gate.py","--help")
        self.assertNotEqual(result.returncode,0)
        self.assertIn("studio-collab",result.stderr)
        shutil.copytree(BASE/"studio-collab",self.root/"studio-collab")
        result=self.cli("manhua-director/scripts/film_gate.py","--help")
        self.assertEqual(result.returncode,0,result.stderr)

    def test_same_policy_on_both_sides(self):
        self.assertIs(film_gate.step,shared.crew.step)
        self.assertIs(skill_rules.MODELS,shared.crew.MODELS)
        for stage,(maker,reviewer) in film_gate.ROLES.items():
            self.assertIn("studio-collab",skill_rules.required(stage))
            self.assertNotEqual(maker,reviewer)
            self.assertEqual(shared.crew.plan(stage)["reviewer"],reviewer)

    def test_replay_refuses_self_review_and_unapproved_paid_round(self):
        replay=shared.crew.replay
        def event(action,actor):
            return dict(action=action,actor=actor,note="fixture")
        draft=[event(a,"gemini") for a in ("make","deliver")]
        with self.assertRaises(ValueError):
            replay("writing",draft+[event("review","gemini")])
        twice=(draft+[event(a,"codex") for a in ("review","revise")])*2
        self.assertEqual(replay("writing",twice,True)["state"],"third")
        with self.assertRaises(ValueError):
            replay("writing",twice+draft,True)
        third=twice+[event("allow-third","human")]+draft
        self.assertEqual(replay("writing",third,True)["state"],"final-human")
        for bad in [event("review","codex"),event("make","gemini")]:
            with self.assertRaises(ValueError):
                replay("writing",third+[bad],True)
