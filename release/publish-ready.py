#!/usr/bin/env python3
"""Verify an SSH submission before publishing its packages to dev."""
import hashlib
import json
from pathlib import Path
import re
import subprocess
import sys
root=Path(__file__).resolve().parents[1]
manifest=json.loads((root/'ready/manifest.json').read_text())
version=manifest['version']
if not re.fullmatch(r'\d+\.\d+\.\d+',version):raise SystemExit('invalid version')
expected={f'dpconn-{platform}-{version}.zip' for platform in ['macos-universal','windows-amd64']}
if set(manifest['packages'])!=expected:raise SystemExit('submission must contain both platform packages')
for name,digest in manifest['packages'].items():
    if hashlib.sha256((root/'ready'/name).read_bytes()).hexdigest()!=digest:raise SystemExit('submission package checksum mismatch')
subprocess.run([sys.executable,str(root/'release/publish.py'),'dev',version,'--packages',str(root/'ready'),'--notes',str(root/'ready/notes.txt')],check=True)
