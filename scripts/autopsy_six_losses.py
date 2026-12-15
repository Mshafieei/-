#!/usr/bin/env python3
"""autopsy_six_losses.py — کالبدشکافی رسمی ۶ باختِ دفتر باداوم + سلامت نشست جاری.

بخش ۱: گواهی CoD برای ۷ معامله‌ی دفتر باداوم (۱ برد / ۶ باخت) طبق قواعد پزشک قانونی
بخش ۲: سلامت نشست‌های v5.1 (شمار topic های ژورنال + رویدادهای gate)
بخش ۳: خلاصه state زنده (aggregates + نمادها + حضور متریک‌های AI)
بخش ۴: وضعیت mirror ها (ضد-اسنپ‌شات)

خروجی: download/ENNEAD-six-losses-autopsy.json + چاپ خلاصه
"""
import json, os, collections

BASE = '/home/z/my-project'
SYMS = ['BTCUSDT', 'ETHUSDT', 'SOLUSDT', 'XRPUSDT', 'DOGEUSDT']
V51_SESSIONS = ['20261211T183257Z', '20261211T223402Z', '20261211T233358Z']

COD_FA = {
    101: 'تزِ در حالِ مرگ (ورود با اطلاعات فرسوده)',
    102: 'برخورد رنج در بازه‌ی نگهداری',
    103: 'براکت اجباری (نفسِ مصنوعی)',
    104: 'مرگ شوکی',
    105: 'سکوت تز تا سقفِ نگهداری',
    106: 'خروج دیرهنگام اکو',
    107: 'باز-ورود شلاقی',
    108: 'مرگ استاپ',
    199: 'بی‌علت',
    'TP': 'خروج سالم (برد)',
    'COST': 'بارِ هزینه (کارمزد+لغزش)',
    '104s': 'شوکِ نجات‌دهنده (خروج زودهنگام سودمند)',
    '101x': 'گرسنگی اطلاعات (پشتیبانی تز در خروج < ۰٫۳۵)',
}

TREATMENT = {
    108: 'v4.5 باند ۰٫۳۸/۰٫۵۰٪ + v5.0 سایزینگ هزینه-آگاه و سایز بر عدسی کیمیاگر',
    103: 'v5.1 ضریب شوک تطبیقی نفس — باند همچنان ثابت (ریسک باقی: اگر براکت همیشه forced باشد)',
    104: 'v4.5 شوک جهت‌آگاه + v5.1 ضریب تطبیقی از خروج‌های شوکی مطلوب',
    101: 'v5.0 علامت‌دار شدن گیت‌ها (F1/F2)، آزمون پایداری (F3)، T1 مهمات زنده، E1 سنجه‌ی واقعی اطلاعات',
    105: 'v5.0 E1: thesis_decay از تایمر به سنجه‌ی اطلاعات تبدیل شد',
    'COST': 'v4.3 سایزینگ هزینه-آگاه + v4.5 سهم هزینه < ۳۵٪',
}


def classify(t):
    """گواهی CoD بر پایه‌ی شواهد دفتر — بدون دست‌زدن به دفتر."""
    certs = []
    r = t.get('pnl_r', 0.0)
    det = t.get('exit_detail') or {}
    bars = det.get('bars_held', 0)
    reason = t.get('exit_reason', '?')
    forced = (t.get('brackets') or {}).get('forced', 0)
    fees = t.get('fees', 0.0) or 0.0
    slip = t.get('slippage_cost', 0.0) or 0.0
    risk = t.get('risk_amount', 1.0) or 1.0
    cost_r = round((fees + slip) / risk, 3)
    win = r > 0

    if reason == 'sl':
        certs.append({'code': 108, 'role': 'primary' if not win else 'contrib'})
        if bars <= 8:
            certs.append({'code': 101, 'role': 'contrib'})
    elif reason == 'shock':
        if win:
            certs.append({'code': 'TP', 'role': 'primary', 'note': 'خروج شوکی در سود — شمرده می‌شود نه کالبدشکافی'})
        else:
            certs.append({'code': 104, 'role': 'primary'})
            if r > -0.6:
                certs.append({'code': '104s', 'role': 'note'})
    elif reason == 'thesis_decay':
        certs.append({'code': 101, 'role': 'primary'})
        sup = det.get('support_at_exit')
        if sup is not None and sup < 0.35:
            certs.append({'code': '101x', 'role': 'note', 'support': sup})
        if bars >= 12:
            certs.append({'code': 105, 'role': 'contrib'})
    elif reason in ('tp', 'take_profit'):
        certs.append({'code': 'TP', 'role': 'primary'})
    else:
        certs.append({'code': 199, 'role': 'primary'})

    if forced >= 1.0:
        certs.append({'code': 103, 'role': 'contrib'})
    if cost_r >= 0.30:
        certs.append({'code': 'COST', 'role': 'contrib'})
    return certs, cost_r


def load_ledgers():
    trades = []
    for sym in SYMS:
        p = f'{BASE}/runs/live/{sym}/trades.jsonl'
        if not os.path.exists(p):
            continue
        for line in open(p, encoding='utf-8'):
            line = line.strip()
            if not line:
                continue
            try:
                t = json.loads(line)
                t['_sym'] = sym
                trades.append(t)
            except Exception as e:
                print(f'[warn] خط خوانده‌نشده در {p}: {e}')
    return trades


def journal_stats():
    out = {}
    gate_events = []
    for sess in V51_SESSIONS:
        sess_counts = collections.Counter()
        for sym in SYMS:
            p = f'{BASE}/runs/live/{sym}/session-{sess}/journal.jsonl'
            if not os.path.exists(p):
                continue
            for line in open(p, encoding='utf-8'):
                line = line.strip()
                if not line:
                    continue
                try:
                    j = json.loads(line)
                except Exception:
                    sess_counts['<bad-line>'] += 1
                    continue
                topic = j.get('topic', '?')
                sess_counts[topic] += 1
                if topic in ('gate.opened', 'gate.closed'):
                    gate_events.append({
                        'session': sess, 'sym': sym, 'topic': topic,
                        'side': (j.get('data') or j.get('payload') or {}).get('side'),
                        'reason': (j.get('data') or j.get('payload') or {}).get('exit_reason'),
                        'ts': j.get('ts'),
                    })
        out[sess] = dict(sess_counts.most_common(20))
    return out, gate_events


def state_summary():
    try:
        d = json.load(open(f'{BASE}/ennead/live/state.json', encoding='utf-8'))
    except Exception as e:
        return {'error': str(e)}
    out = {'top_keys': list(d.keys())}
    out['aggregate'] = d.get('aggregate')
    # نمادها: هر کلید سطح-بالا که نامش نماد است
    per = {}
    for k, v in d.items():
        if k in SYMS and isinstance(v, dict):
            sel = {}
            for kk, vv in v.items():
                if isinstance(vv, (int, float, str, bool)) and any(
                        t in kk.lower() for t in
                        ['trade', 'win', 'loss', 'pnl', 'equity', 'consec', 'halt',
                         'theta', 'pos', 'open', 'silent', 'cadence', 'tilt', 'dd']):
                    sel[kk] = vv
            per[k] = sel
    out['per_symbol'] = per or '(ساختار متفاوت — کلیدهای نماد در سطح بالا نیستند)'
    # حضور AI: جستجوی بازگشتی کلیدهای حاوی ai/agent/adaptive/learner
    found = []

    def walk(o, path, depth):
        if depth > 4 or len(found) > 60:
            return
        if isinstance(o, dict):
            for k, v in o.items():
                kp = f'{path}.{k}'
                if any(t in str(k).lower() for t in ('ai_', 'agent', 'adaptive', 'learner', 'ewma', 'scale_learned')):
                    if isinstance(v, (int, float, str, bool)):
                        found.append((kp, v))
                    else:
                        found.append((kp, f'<{type(v).__name__} len={len(v) if hasattr(v, "__len__") else "?"}>'))
                walk(v, kp, depth + 1)
        elif isinstance(o, list):
            for i, v in enumerate(o[:12]):
                walk(v, f'{path}[{i}]', depth + 1)

    walk(d, '', 0)
    out['ai_presence'] = found[:60]
    return out


def main():
    report = {}
    # ---------- بخش ۱: کالبدشکافی ----------
    trades = load_ledgers()
    rows = []
    for t in trades:
        certs, cost_r = classify(t)
        primary = next((c['code'] for c in certs if c.get('role') == 'primary'), None)
        rows.append({
            'id': t.get('id'), 'symbol': t.get('symbol', t.get('_sym')),
            'session': t.get('session'), 'side': t.get('side'),
            'bars_held': (t.get('exit_detail') or {}).get('bars_held'),
            'exit_reason': t.get('exit_reason'),
            'pnl': round(t.get('pnl', 0.0), 2),
            'pnl_r': round(t.get('pnl_r', 0.0), 3),
            'cost_r': cost_r,
            'bracket': f"{(t.get('brackets') or {}).get('sl_pct')}/{(t.get('brackets') or {}).get('tp_pct')} forced={(t.get('brackets') or {}).get('forced')}",
            'primary_cod': primary,
            'primary_cod_fa': COD_FA.get(primary, '?'),
            'all_codes': [c['code'] for c in certs],
            'certificates': certs,
            'thesis': t.get('thesis_snapshot'),
        })
    losses = [r for r in rows if r['pnl_r'] <= 0]
    wins = [r for r in rows if r['pnl_r'] > 0]
    cost_total = sum(r['cost_r'] for r in rows)
    report['ledger'] = rows
    report['stats'] = {
        'n': len(rows), 'losses': len(losses), 'wins': len(wins),
        'net_pnl': round(sum(r['pnl'] for r in rows), 2),
        'avg_loss_r': round(sum(r['pnl_r'] for r in losses) / len(losses), 3) if losses else 0,
        'avg_cost_r': round(cost_total / len(rows), 3) if rows else 0,
        'tp_hits': sum(1 for r in rows if r['exit_reason'] in ('tp', 'take_profit')),
        'forced_brackets': sum(1 for r in rows if 'forced=1' in r['bracket'].replace('1.0', '1')),
        'primary_cod_counts': dict(collections.Counter(str(r['primary_cod']) for r in losses)),
        'all_cod_counts': dict(collections.Counter(str(c) for r in losses for c in r['all_codes'])),
    }
    report['treatment_map'] = {str(k): v for k, v in TREATMENT.items()}

    # ---------- بخش ۲: نشست‌های v5.1 ----------
    jsess, gate_events = journal_stats()
    report['v51_sessions'] = jsess
    report['v51_gate_events'] = gate_events

    # ---------- بخش ۳: state زنده ----------
    report['live_state'] = state_summary()

    # ---------- بخش ۴: mirror ها ----------
    tm = '/tmp/dash-mirror'
    dm = f'{BASE}/engine-build-mirror/dash'
    report['mirrors'] = {
        'tmp_dash_mirror': {
            'exists': os.path.isdir(tm),
            'node_modules': os.path.isdir(f'{tm}/node_modules'),
            'next': os.path.isdir(f'{tm}/.next'),
        },
        'durable_engine_build_mirror': {
            'exists': os.path.isdir(dm),
            'dash_next': os.path.isdir(f'{dm}/dash-next'),
        },
        'dashboard_node_modules': os.path.isdir(f'{BASE}/dashboard/node_modules'),
        'dashboard_build_id': os.path.isfile(f'{BASE}/dashboard/.next/BUILD_ID'),
    }

    outp = f'{BASE}/download/ENNEAD-six-losses-autopsy.json'
    with open(outp, 'w', encoding='utf-8') as f:
        json.dump(report, f, ensure_ascii=False, indent=2)

    # ---------- چاپ خلاصه ----------
    print('== ۱) دفتر باداوم ==')
    for r in rows:
        print(f"{r['id']} {r['symbol']:9s} {r['side']:5s} {str(r['bars_held']):>3s}بار "
              f"خروج={r['exit_reason']:13s} {r['pnl']:+8.2f}$ ({r['pnl_r']:+.2f}R) "
              f"هزینه={r['cost_r']:.2f}R | علت اولیه: {r['primary_cod']} {r['primary_cod_fa']}")
    print('آمار:', json.dumps(report['stats'], ensure_ascii=False))
    print()
    print('== ۲) نشست‌های v5.1 (شمار topic ها) ==')
    for s, c in jsess.items():
        print(s, json.dumps(c, ensure_ascii=False))
    print('رویدادهای gate:', json.dumps(gate_events[:20], ensure_ascii=False))
    print()
    print('== ۳) state زنده ==')
    print(json.dumps(report['live_state'], ensure_ascii=False, default=str)[:3500])
    print()
    print('== ۴) mirror ها ==')
    print(json.dumps(report['mirrors']))
    print()
    print('ذخیره شد →', outp)


if __name__ == '__main__':
    main()
