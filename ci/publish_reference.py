#!/usr/bin/env python3
"""Publish the reference folders of the Curiosity AI project to Google Drive.

    Curiosity AI / Curiosity AI /                 company data room: masters, payroll, Carta, contracts, partners, lease,
                                                  control checks, Read Me + Sample Contracts (generate/build_drive_package.py)
    Curiosity AI / Recon Template / <YYYY-MM> /   blank reconciliation templates per account group + close checklist
                                                  (generate/build_close_folder.py)

    python ci/publish_reference.py --close 2026-10-31
"""
import argparse
import glob
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from build_close_workbook import last_month_end  # noqa: E402
from drive import DATA_ROOM, TEMPLATES, _service, folder_link, upload  # noqa: E402

ap = argparse.ArgumentParser()
ap.add_argument("--close", default=os.environ.get("CLOSE_DATE") or None)
a = ap.parse_args()
close = a.close or last_month_end()
period = close[:7]

subprocess.run([sys.executable, os.path.join(ROOT, "generate", "build_drive_package.py")], check=True, stdout=subprocess.DEVNULL)
subprocess.run([sys.executable, os.path.join(ROOT, "generate", "build_close_folder.py"), "--close", close], check=True, stdout=subprocess.DEVNULL)

pkg = os.path.join(ROOT, "drive_package")
svc = _service()
jobs = [(f, DATA_ROOM) for f in sorted(glob.glob(os.path.join(pkg, "*.xlsx")) + glob.glob(os.path.join(pkg, "*.html")))]
jobs += [(f, DATA_ROOM + ["Sample Contracts"]) for f in sorted(glob.glob(os.path.join(pkg, "sample_contracts", "*.html")))]
jobs += [(f, TEMPLATES + [period]) for f in sorted(glob.glob(os.path.join(pkg, f"close_{period}", "*.xlsx")))]
for f, folder in jobs:
    upload(f, folder, service=svc)
    print(f"{' / '.join(folder)} / {os.path.basename(f)}")

lines = [f"### Curiosity AI - reference folders ({len(jobs)} files)", "",
         f"- [Curiosity AI (data room)]({folder_link(DATA_ROOM)})",
         f"- [Recon Template / {period}]({folder_link(TEMPLATES + [period])})"]
print("\n".join(lines))
if os.environ.get("GITHUB_STEP_SUMMARY"):
    open(os.environ["GITHUB_STEP_SUMMARY"], "a").write("\n".join(lines) + "\n")
