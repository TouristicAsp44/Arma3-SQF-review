import os
import sys
from pathlib import Path

sys.dont_write_bytecode = True
os.environ.setdefault("PYTHONDONTWRITEBYTECODE", "1")

plugin_root = Path(__file__).resolve().parent.parent
scripts_dir = plugin_root / "skills" / "arma3-sqf-review" / "scripts"

for d in [plugin_root, scripts_dir]:
    sd = str(d)
    if sd not in sys.path:
        sys.path.insert(0, sd)
