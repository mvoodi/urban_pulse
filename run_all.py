"""Run the whole pipeline in order.

    python run_all.py            # uses raw files already in data/raw (downloads missing ones)
    python run_all.py --force    # downloads every raw file again
"""
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent
STEPS = ["01_collect.py", "02_clean.py", "03_load_db.py", "04_sql_queries.py",
         "05_eda.py", "06_clustering.py", "07_forecast.py"]

for step in STEPS:
    t = time.time()
    print(f"\n=== {step} ===", flush=True)
    args = [sys.executable, str(ROOT / "src" / step)]
    if step == "01_collect.py" and "--force" in sys.argv:
        args.append("--force")
    r = subprocess.run(args, cwd=ROOT / "src")
    if r.returncode != 0:
        sys.exit(f"{step} failed with code {r.returncode}")
    print(f"--- {step} done in {time.time() - t:.0f}s")

print("\nAll steps finished. Start the dashboard with:  streamlit run app/app.py")
