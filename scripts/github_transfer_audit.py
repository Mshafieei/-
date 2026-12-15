#!/usr/bin/env python3
"""github_transfer_audit.py — ممیزی کامل پروژه برای انتقال به GitHub (v1.0)

فقط-خواندنی: هیچ فایلی را تغییر نمی‌دهد. امنیت: مقادیر حساس هرگز چاپ
نمی‌شوند — فقط نام کلید/الگو و تعداد وقوع.
"""
import os
import re
import json
from collections import Counter

BASE = '/home/z/my-project'
EXCLUDE_DIRS = {'node_modules', '.next', '.git', '__pycache__', '.venv', 'venv',
                '.turbo', 'out', 'dist'}
SKIP_TOP = {'skills', 'upload', 'upload_extracted', 'download', 'tool-results'}
TEXT_EXT = {'.py', '.js', '.ts', '.tsx', '.mjs', '.json', '.sh', '.md', '.yml',
            '.yaml', '.toml', '.ini', '.cfg', '.env', '.txt', '.example', '.html'}
MAX_SCAN = 1_500_000

PATTERNS = {
    'api_key': r'(?i)api[_-]?key',
    'secret': r'(?i)secret',
    'password': r'(?i)passw(?:ord)?d|\bpwd\b',
    'token': r'(?i)\btoken\b|auth[_-]?key',
    'bearer': r'(?i)bearer\s+[a-z0-9]',
    'private_key': r'(?i)private[_-]?key|BEGIN (RSA|OPENSSH|EC)',
    'webhook': r'(?i)webhook',
    'db_url': r'(?i)database[_-]?url|postgres(?:ql)?://|mysql://|mongodb(\+srv)?://',
}
REF_RE = re.compile(r'environ|getenv|process\.env|import\.meta\.env|ENV\[|\.get\(')
LIT_RE = re.compile(r'[:=]\s*["\'][^"\']{8,}["\']')


def walk(root, exclude_release_snapshots=False):
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = [d for d in dirnames if d not in EXCLUDE_DIRS]
        if exclude_release_snapshots and 'RELEASES' in dirpath:
            dirnames[:] = []
            continue
        for fn in filenames:
            yield os.path.join(dirpath, fn)


def rel(p):
    return os.path.relpath(p, BASE)


def loc(path):
    try:
        with open(path, errors='replace') as f:
            return sum(1 for _ in f)
    except OSError:
        return 0


print('=' * 70)
print('SECTION 1 — شمارش per دایرکتوری سطح بالا (بدون node_modules/.next/.git)')
print('=' * 70)
rows = []
for entry in sorted(os.listdir(BASE)):
    p = os.path.join(BASE, entry)
    if os.path.isfile(p):
        rows.append((entry, 0, 1, os.path.getsize(p)))
        continue
    nf = nd = sz = 0
    for dp, dns, fns in os.walk(p):
        dns[:] = [d for d in dns if d not in EXCLUDE_DIRS]
        nd += len(dns)
        for fn in fns:
            try:
                sz += os.path.getsize(os.path.join(dp, fn))
                nf += 1
            except OSError:
                pass
    rows.append((entry + '/', nd, nf, sz))
total_f = sum(r[2] for r in rows)
total_d = sum(r[1] for r in rows)
total_s = sum(r[3] for r in rows)
for name, nd, nf, sz in sorted(rows, key=lambda r: -r[3]):
    print(f'  {sz/1e6:9.2f} MB  {nf:6d} files  {nd:4d} dirs  {name}')
print(f'  TOTAL: {total_f} files, {total_d} dirs, {total_s/1e6:.1f} MB')

print()
print('=' * 70)
print('SECTION 2 — موتور معاملاتی ennead/ (بدون اسنپ‌شات‌های RELEASES داخلی)')
print('=' * 70)
for sub in ('bots', 'core', 'data', 'tools', 'ai', 'agents', 'configs', 'examples'):
    d = os.path.join(BASE, 'ennead', sub)
    if not os.path.isdir(d):
        continue
    files = sorted(os.listdir(d))
    py = [f for f in files if f.endswith('.py')]
    print(f'  ennead/{sub}/: {len(files)} files ({len(py)} py)')
    if sub in ('bots', 'tools', 'core', 'data', 'ai'):
        for f in sorted(files):
            if f.endswith(('.py',)):
                print(f'      {f:22s} {loc(os.path.join(d, f)):5d} LOC')
    elif sub == 'configs':
        for f in sorted(files):
            print(f'      {f}')
    elif sub == 'agents':
        print(f'      docs: {", ".join(sorted(files))}')
print(f'  ennead/engine.py: {loc(os.path.join(BASE, "ennead", "engine.py"))} LOC')
snap = os.path.join(BASE, 'ennead', 'RELEASES')
if os.path.isdir(snap):
    print(f'  [اسنپ‌شات نسخه‌ها در ennead/RELEASES/: {sorted(os.listdir(snap))}]')

print()
print('=' * 70)
print('SECTION 3 — داشبورد dashboard/')
print('=' * 70)
dd = os.path.join(BASE, 'dashboard')
src = []
for p in walk(dd):
    src.append(p)
for p in sorted(src):
    print(f'  {rel(p)}')
print(f'  total dashboard source files: {len(src)}')

print()
print('=' * 70)
print('SECTION 4 — سایر ماژول‌ها (تصمیم/ریسک/اتصال صرافی/سرویس‌ها)')
print('=' * 70)
for top, label in (('realdata', 'paper-trading اتصال bybit (realdata)'),
                   ('vrc', 'موتور VRC قدیمی'),
                   ('vrc_scalp', 'کتابخانه vrc_scalp'),
                   ('vrc-scalp-v199', 'اسنپ‌شات v199'),
                   ('engine-host', 'engine-host'),
                   ('public-site', 'سایت عمومی آینه'),
                   ('mini-services', 'mini-services (engine-watchdog TS)'),
                   ('engine-build-mirror', 'میرور بیلد (آرتیفکت)'),
                   ('engine-state-mirror', 'میرور state خودکامیت')):
    d = os.path.join(BASE, top)
    if not os.path.isdir(d):
        continue
    allf = [p for p in walk(d)]
    pys = [p for p in allf if p.endswith('.py')]
    tss = [p for p in allf if p.endswith(('.ts', '.tsx'))]
    print(f'  {top}/ [{label}]: {len(allf)} files ({len(pys)} py, {len(tss)} ts)')

print()
print('=' * 70)
print('SECTION 5 — تست‌ها و اعتبارسنجی')
print('=' * 70)
tests = []
for p in walk(BASE):
    fn = os.path.basename(p)
    if fn.startswith('test_') or fn.endswith('_test.py') or fn == 'conftest.py' \
       or 'validation' in fn.lower() or 'validity' in fn.lower() or fn.startswith('test'):
        if '/.git/' not in p:
            tests.append(p)
for p in sorted(tests):
    print(f'  {rel(p)}')
print(f'  total test/validation files: {len(tests)}')

print()
print('=' * 70)
print('SECTION 6 — اسکن امنیتی (نام الگو فقط؛ مقدار هرگز چاپ نمی‌شود)')
print('=' * 70)
scan_roots = ['ennead', 'scripts', 'dashboard', 'realdata', 'vrc', 'vrc_scalp',
              'vrc-scalp-v199', 'mini-services', 'public-site', 'engine-host',
              'RELEASES', 'engine-state-mirror']
root_files = [os.path.join(BASE, f) for f in os.listdir(BASE)
              if os.path.isfile(os.path.join(BASE, f))]
literal_hits, ref_only = [], Counter()
json_key_hits = []
for root in scan_roots:
    d = os.path.join(BASE, root)
    if not os.path.isdir(d):
        continue
    for p in walk(d):
        if os.path.getsize(p) > MAX_SCAN or os.path.splitext(p)[1] not in TEXT_EXT:
            continue
        hits = Counter()
        refs = Counter()
        try:
            with open(p, errors='replace') as f:
                for line in f:
                    for name, pat in PATTERNS.items():
                        if re.search(pat, line):
                            if REF_RE.search(line):
                                refs[name] += 1
                            elif LIT_RE.search(line):
                                hits[name] += 1
        except OSError:
            continue
        if hits:
            literal_hits.append((rel(p), dict(hits)))
        elif refs:
            ref_only[rel(p)] = sum(refs.values())
print('--- فایل‌هایی با «مقدار لیترال» مشکوک (بازبینی دستی لازم) ---')
for rp, h in sorted(literal_hits):
    print(f'  {rp}: {h}')
print(f'--- فایل‌هایی با فقط ارجاع کدی (امن): {len(ref_only)} فایل ---')
for rp, c in ref_only.most_common(12):
    print(f'  {c:4d} refs  {rp}')
print('--- کلیدهای حساس در JSONهای کانفیگ (نام کلید فقط) ---')
for jp in [os.path.join(BASE, '.zcode-site.json'),
           os.path.join(BASE, 'scripts', 'state-pusher.json'),
           os.path.join(BASE, 'ennead', 'configs', 'live.json'),
           os.path.join(BASE, 'ennead', 'configs', 'live-experiment.json'),
           os.path.join(BASE, 'ennead', 'configs', 'default.json')]:
    try:
        obj = json.load(open(jp))
    except Exception:
        continue
    def keyscan(o, prefix=''):
        if isinstance(o, dict):
            for k, v in o.items():
                pk = f'{prefix}.{k}' if prefix else k
                if re.search(r'(?i)token|secret|key|pass|auth|url', str(k)):
                    filled = bool(v) if not isinstance(v, (dict, list)) else 'obj'
                    json_key_hits.append((rel(jp), pk, filled))
                keyscan(v, pk)
    keyscan(obj)
for f_, k, filled in json_key_hits:
    print(f'  {f_} :: {k} (filled={filled})')

print()
print('=' * 70)
print('SECTION 7 — فایل‌های با نام حساس (هر جا باشند)')
print('=' * 70)
name_pat = re.compile(r'(?i)^\.env|\.pem$|\.key$|\.p12$|\.pfx$|^id_rsa|secret|credential')
found = 0
for p in walk(BASE):
    if name_pat.search(os.path.basename(p)) and '/.git/' not in p:
        print(f'  {rel(p)}')
        found += 1
print(f'  total: {found}')

print()
print('=' * 70)
print('SECTION 8 — بزرگ‌ترین فایل‌ها (۱۵)')
print('=' * 70)
sized = []
for p in walk(BASE):
    try:
        sized.append((os.path.getsize(p), rel(p)))
    except OSError:
        pass
for sz, rp in sorted(sized, reverse=True)[:15]:
    print(f'  {sz/1e6:9.2f} MB  {rp}')

print()
print('=' * 70)
print('SECTION 9 — خلاصه LOC')
print('=' * 70)
loc_total = Counter()
for root in ('ennead', 'dashboard', 'realdata', 'vrc', 'vrc_scalp',
             'mini-services', 'public-site', 'engine-host'):
    d = os.path.join(BASE, root)
    if not os.path.isdir(d):
        continue
    excl_snap = (root == 'ennead')
    for p in walk(d, exclude_release_snapshots=excl_snap):
        ext = os.path.splitext(p)[1]
        if ext in ('.py', '.ts', '.tsx', '.js'):
            loc_total[ext] += loc(p)
for ext, n in sorted(loc_total.items()):
    print(f'  {ext}: {n:,} lines')
print('DONE')
