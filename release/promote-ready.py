#!/usr/bin/env python3
"""Run an approved release promotion from workflow inputs or an SSH request."""
import json
import os
from pathlib import Path
import re
import subprocess
import sys
root=Path(__file__).resolve().parents[1]
version=os.environ.get('RELEASE_VERSION','')
channel=os.environ.get('RELEASE_CHANNEL','')
if os.environ.get('GITHUB_EVENT_NAME')=='push':
    request=json.loads((root/'promotion.json').read_text())
    version,channel=request['version'],request['channel']
    if os.environ.get('GITHUB_REF_NAME')!=f'promotion/{version}-{channel}':
        raise SystemExit('promotion branch does not match its request')
if not re.fullmatch(r'\d+\.\d+\.\d+',version) or channel not in ['uat','prod']:
    raise SystemExit('choose a three-part version and uat or prod')
subprocess.run([sys.executable,str(root/'release/publish.py'),channel,version],check=True)
