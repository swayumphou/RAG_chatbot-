"""Run the Telegram bot on the synthetic TEST data (no real student data).

From the repo root, with Docker Desktop (Qdrant) and Ollama running:

    .venv\\Scripts\\python.exe scripts\\run_bot_test.py --check   # readiness check
    .venv\\Scripts\\python.exe scripts\\run_bot_test.py           # start; Ctrl+C stops it

- Collection: rupp_senior_projects_test (KB_COLLECTION); DSE Course uses rupp_dse_curriculum_v1.
- SQLite:     data/kb_test.sqlite3 (instead of the empty real data/kb.sqlite3).
- Token, salt, and Gemma settings come from the repo's .env.
- The repo is appended to the END of sys.path, so the repo's datasets/ folder
  does not shadow the Hugging Face `datasets` package that bge-m3 needs.
- Run only ONE copy at a time: Telegram allows one polling bot per token.
"""

import os
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
os.chdir(REPO)
sys.path.append(str(REPO))
os.environ.setdefault("KB_COLLECTION", "rupp_senior_projects_test")
os.environ.setdefault("HF_HUB_OFFLINE", "1")  # bge-m3 is cached; no Hugging Face check

import store.db  # noqa: E402

store.db.DEFAULT_DB_PATH = REPO / "data" / "kb_test.sqlite3"

from bot.main import main  # noqa: E402

sys.exit(main(sys.argv[1:]))
