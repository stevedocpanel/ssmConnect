#!/usr/bin/env python3
"""Publish dev packages, or promote the exact same assets dev -> uat -> prod.
Requires GH_TOKEN/GITHUB_TOKEN, or an authenticated GitHub CLI. Never stores tokens.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import urllib.request
import urllib.error

REPO = 'stevedocpanel/ssmConnect'
API = f'https://api.github.com/repos/{REPO}'
PATTERN = re.compile(r'^v(\d+)\.(\d+)\.(\d+)-(dev|uat|prod)$')

def token():
    value = os.environ.get('GH_TOKEN') or os.environ.get('GITHUB_TOKEN')
    if not value:
        try:
            value = subprocess.check_output(['gh', 'auth', 'token'], text=True).strip()
        except (OSError, subprocess.CalledProcessError):
            raise SystemExit('Authenticate with gh auth login, or set GH_TOKEN with Contents: read/write for this repository.')
    return value

TOKEN = None

def request(url, method='GET', data=None, content_type='application/json'):
    headers = {'User-Agent': 'DPCONN-release', 'Accept': 'application/vnd.github+json', 'Authorization': f'Bearer {TOKEN}'}
    if data is not None:
        if not isinstance(data, bytes):
            data = json.dumps(data).encode()
        headers['Content-Type'] = content_type
    req = urllib.request.Request(url, data=data, headers=headers, method=method)
    with urllib.request.urlopen(req, timeout=300) as response:
        result = response.read()
    return json.loads(result) if result else None

def releases():
    result = []
    page = 1
    while True:
        rows = request(f'{API}/releases?per_page=100&page={page}')
        result.extend(rows)
        if len(rows) < 100:
            return result
        page += 1

def get_release(tag):
    return request(f'{API}/releases/tags/{tag}')

def download_asset(asset):
    digest = asset.get('digest', '')
    if not digest.startswith('sha256:'):
        raise SystemExit(f"GitHub SHA-256 digest missing for {asset['name']}")
    # Published assets in this public repository need no credentials. Do not send
    # the publishing token through GitHub's cross-host download redirect.
    with urllib.request.urlopen(asset['browser_download_url'], timeout=300) as response:
        body = response.read(400 * 1024 * 1024 + 1)
    if len(body) != asset['size'] or 'sha256:' + hashlib.sha256(body).hexdigest() != digest:
        raise SystemExit(f"Release asset integrity check failed: {asset['name']}")
    return body

def clean_retention():
    for channel in ('dev', 'uat', 'prod'):
        rows = [r for r in releases() if PATTERN.fullmatch(r['tag_name']) and r['tag_name'].endswith('-' + channel) and not r['draft']]
        rows.sort(key=lambda r: tuple(map(int, PATTERN.fullmatch(r['tag_name']).groups()[:3])), reverse=True)
        for old in rows[3:]:
            request(f"{API}/releases/{old['id']}", 'DELETE')
            request(f"{API}/git/refs/tags/{old['tag_name']}", 'DELETE')
            print('Removed expired release', old['tag_name'])

def main():
    global TOKEN
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('channel', choices=['dev', 'uat', 'prod'])
    parser.add_argument('version', help='Three-part version, for example 0.6.0')
    parser.add_argument('--packages', type=Path, help='Folder containing both desktop ZIPs; dev only')
    parser.add_argument('--notes', type=Path, help='Release notes text file; dev only')
    parser.add_argument('--target', default='main', help='Git commit or branch for new release tags')
    args = parser.parse_args()
    if not re.fullmatch(r'\d+\.\d+\.\d+', args.version):
        parser.error('version must have three numeric components')
    TOKEN = token()
    tag = f'v{args.version}-{args.channel}'
    existing = releases()
    if any(r['tag_name'] == tag for r in existing):
        raise SystemExit(f'{tag} already exists. Published releases cannot be overwritten. Bump the version for another dev build; remove an incomplete draft manually before retrying.')
    newer = [r for r in existing if (m := PATTERN.fullmatch(r['tag_name'])) and m[4] == args.channel and tuple(map(int, m.groups()[:3])) > tuple(map(int, args.version.split('.'))) and not r['draft']]
    if newer:
        raise SystemExit('Cannot publish an older version as the newest channel release. Rollback is available in the desktop app.')
    names = [f'dpconn-{platform}-{args.version}.zip' for platform in ('macos-universal', 'windows-amd64')]
    packages = {}
    source = None
    if args.channel == 'dev':
        if not args.packages or not args.notes:
            parser.error('dev requires --packages and --notes')
        for name in names:
            path = args.packages / name
            if not path.is_file():
                raise SystemExit(f'Missing package: {path}')
            packages[name] = path.read_bytes()
        notes = args.notes.read_text()
    else:
        previous = 'dev' if args.channel == 'uat' else 'uat'
        source = get_release(f'v{args.version}-{previous}')
        if source['draft']:
            raise SystemExit('Previous channel must be published before promotion')
        for name in names:
            asset = next((a for a in source['assets'] if a['name'] == name), None)
            if not asset:
                raise SystemExit(f'Previous channel is missing {name}')
            packages[name] = download_asset(asset)
        notes = source.get('body', '')
    # Upload all platforms into a draft, then publish together so clients cannot
    # see a half-built release. Existing versions are never edited in place.
    release = request(f'{API}/releases', 'POST', {'tag_name': tag, 'target_commitish': source['target_commitish'] if source else args.target, 'name': f'DPCONN {args.version} — {args.channel}', 'body': notes, 'draft': True, 'prerelease': args.channel != 'prod'})
    upload_url = release['upload_url'].split('{')[0]
    for name, body in packages.items():
        result = request(upload_url + '?name=' + name, 'POST', body, 'application/zip')
        if result.get('digest') != 'sha256:' + hashlib.sha256(body).hexdigest():
            raise SystemExit('GitHub digest did not match uploaded package; draft left unpublished for investigation.')
    request(f"{API}/releases/{release['id']}", 'PATCH', {'draft': False, 'make_latest': 'true' if args.channel == 'prod' else 'false'})
    print(f'Published https://github.com/{REPO}/releases/tag/{tag}')
    clean_retention()

if __name__ == '__main__':
    try:
        main()
    except urllib.error.HTTPError as error:
        print(f'GitHub request failed: HTTP {error.code}. Check authentication and repository access.', file=sys.stderr)
        sys.exit(1)
