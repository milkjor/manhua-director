"""Shared interface used only for multi-agent work. No discovery or remote fetch."""
import importlib.util
from pathlib import Path

TEAM=Path(__file__).resolve().parents[2]/"studio-collab"
module=TEAM/"scripts"/"coordination.py"
if not all(p.is_file() and p.resolve()==p for p in (TEAM/"SKILL.md",module)):
    raise SystemExit("协作需在总导演旁安装同版本 studio-collab。单人查阅、素材索引和专业路由可照常使用。")
spec=importlib.util.spec_from_file_location("studio_coordination",module)
crew=importlib.util.module_from_spec(spec)
spec.loader.exec_module(crew)
if crew.API_VERSION!=1:
    raise SystemExit("请核对两个 Skill 的协作接口版本")
MODELS,ROLES,PAID_MEDIA,step=crew.MODELS,crew.ROLES,crew.PAID_MEDIA,crew.step
