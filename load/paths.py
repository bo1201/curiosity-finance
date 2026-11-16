"""Find a table's CSV in data/<schema>/ by table name (used by the answer key and the Drive package builder)."""
import glob
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def csv(name):
    name = name[:-4] if name.endswith(".csv") else name
    name = name.replace("-", "_")
    hits = glob.glob(os.path.join(ROOT, "data", "*", name + ".csv"))
    if len(hits) != 1:
        raise FileNotFoundError(f"{name}: {hits or 'not found'} under data/<schema>/")
    return hits[0]
