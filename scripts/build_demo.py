"""Build the static Pyodide demo into _site/ (run scripts/install.py first)."""

import gzip
import shutil
import sqlite3
import zipfile
from pathlib import Path

import python_multipart

ROOT = Path(__file__).resolve().parent.parent
SITE = ROOT / "_site"
TABLE = "house_precinct_general"

shutil.rmtree(SITE, ignore_errors=True)
shutil.copytree(ROOT / "demo", SITE)
shutil.copytree(ROOT / "pyvot" / "static", SITE / "app" / "static")

with zipfile.ZipFile(SITE / "pyvot.zip", "w", zipfile.ZIP_DEFLATED) as archive:
    for path in (ROOT / "pyvot").rglob("*"):
        if path.is_file() and "__pycache__" not in path.parts:
            archive.write(path, path.relative_to(ROOT))
    # Pyodide ships fastapi and jinja2 but not python-multipart (pure Python).
    vendored = Path(python_multipart.__file__).parent
    for path in vendored.rglob("*.py"):
        archive.write(path, path.relative_to(vendored.parent))

# Precinct-level rows (~840k) are too heavy for a browser; aggregate them away.
db = SITE / "elections.db"
with sqlite3.connect(db) as conn:
    conn.execute("ATTACH ? AS src", (str(ROOT / "elections.db"),))
    conn.execute(
        f"""
        CREATE TABLE {TABLE} (
            state TEXT, county_name TEXT, candidate TEXT, party_detailed TEXT,
            party_simplified TEXT, mode TEXT, office TEXT, district TEXT,
            votes INTEGER, precincts INTEGER
        )
        """
    )
    conn.execute(
        f"""
        INSERT INTO {TABLE}
        SELECT state, county_name, candidate, party_detailed, party_simplified,
               mode, office, printf('%02d', district), SUM(votes), COUNT(*)
        FROM src.{TABLE}
        GROUP BY 1, 2, 3, 4, 5, 6, 7, 8
        """
    )
conn.close()
with sqlite3.connect(db) as conn:
    conn.execute("VACUUM")
conn.close()
with db.open("rb") as src, gzip.open(f"{db}.gz", "wb") as dst:
    shutil.copyfileobj(src, dst)
db.unlink()

for path in sorted(SITE.rglob("*")):
    if path.is_file():
        print(f"{path.stat().st_size:>10,}  {path.relative_to(SITE)}")
