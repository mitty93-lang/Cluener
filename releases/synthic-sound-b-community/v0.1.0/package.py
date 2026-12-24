"""Deterministic source-only community distribution; no audio/config/state."""
import hashlib,sys,zipfile
from pathlib import Path
root=Path(__file__).resolve().parent
allowed={'LICENSE-SYNTHICSOFT-ATTRIBUTION','README.md','PROVENANCE.md','sound_b.py','web/index.html','web/style.css','web/app.js','examples/cues.json','examples/mcp-config.json','test_sound_b.py','ui_fixture.cjs','browser_check.py','package.py','TRANSITION.md','CUE-EDITING.md','examples/agent-use.md'}
names=[]
for row in (root/'SHA256SUMS').read_text().splitlines():
 h,n=row.split('  ',1);f=root/n
 if n not in allowed or n in names or f.is_symlink() or hashlib.sha256(f.read_bytes()).hexdigest()!=h:raise SystemExit('invalid package source '+n)
 names.append(n)
if set(names)!=allowed:raise SystemExit('incomplete package source')
names.append('SHA256SUMS')
with zipfile.ZipFile(sys.argv[1],'x') as z:
 for n in sorted(names):
  i=zipfile.ZipInfo(n,(2020,1,1,0,0,0));i.external_attr=0o100644<<16;i.compress_type=zipfile.ZIP_DEFLATED;z.writestr(i,(root/n).read_bytes(),compresslevel=9)
