"""Write the LangGraph diagram to docs/graph.mmd (Mermaid)."""
import os
import sys
import tempfile
from pathlib import Path

root = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(root))
tmp = tempfile.mkdtemp()
os.environ.update(SKA_KEYS_FILE=f"{tmp}/k.json", SKA_AUDIT_LOG=f"{tmp}/a.jsonl", SKA_USE_LLM="0")
from ska.agent import Agent  # noqa: E402
from ska.service import KnowledgeService  # noqa: E402

(root / "docs").mkdir(exist_ok=True)
(root / "docs" / "graph.mmd").write_text(Agent(KnowledgeService()).mermaid())
print("wrote docs/graph.mmd")
