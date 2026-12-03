"""Inject demo data into the single-file template and write zhigeng-demo.html."""
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
data = (HERE / "demo-data.json").read_text(encoding="utf8")
template = (HERE / "template.html").read_text(encoding="utf8")
if "/*__DATA__*/" not in template:
    raise SystemExit("template placeholder missing")
html = template.replace("/*__DATA__*/", data)
out = ROOT / "zhigeng-demo.html"
out.write_text(html, encoding="utf8")
print(f"wrote {out} ({out.stat().st_size} bytes)")
