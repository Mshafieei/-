// Persian label maps + lookups.

export const TOPIC_FA: Record<string, string> = {
  'fovea.detection': 'تشخیص فووِیا',
  'fovea.conflict': 'تعارض',
  'fovea.shadow': 'تشخیص سایه‌ای (v5.3)',
  'assayer.lens': 'لنز کیمیاگر',
  'scribe.anomaly': 'ناهنجاری کاتب',
  'trigger.proposal': 'پیشنهاد ورود',
  'echo.proposal': 'پیشنهاد خروج',
  'breath.brackets': 'براکت',
  'breath.hit': 'برخورد براکت',
  'breath.alarm': 'هشدار شوک',
  'gate.opened': 'باز شدن پوزیشن',
  'gate.closed': 'بسته شدن پوزیشن',
  'gate.rejected': 'رد پیشنهاد',
  'coroner.cod': 'گواهی مرگ',
  'coroner.alert': 'هشدار ساختاری',
  'immune.alert': 'هشدار ایمنی',
  'immune.antibody': 'آنتی‌بادی',
  'maestro.halt': 'هالت',
  'maestro.resume': 'ادامه',
  'maestro.patch': 'پچ زنده',
  // non-signal topics that appear in scribe/bus counts:
  candle: 'کندل',
  heartbeat: 'ضربان',
  'immune.canary': 'قناری ایمنی',
  'maestro.session_start': 'شروع نشست',
  'maestro.session_end': 'پایان نشست',
};

export function topicFa(t?: string | null): string {
  if (!t) return '—';
  return TOPIC_FA[t] ?? t;
}

/**
 * Coroner CoD codes (cause of death) — FULL v5.3 table per STATE_SCHEMA v2.
 * Trade deaths: 101..109, 199. Engine syndromes (synthetic, no corpse): 190..192.
 */
export const COD_FA: Record<number, string> = {
  101: 'تشخیص کهنه',
  102: 'برخورد رنج',
  103: 'نفس مصنوعی',
  104: 'مرگ شوکی',
  105: 'اتمام سکوت',
  106: 'تأخیر پژواک',
  107: 'بازگشت شلاقی',
  108: 'مرگِ استاپ',
  109: 'عوارضِ غالب',
  190: 'بی‌کادانسی',
  191: 'مرگِ کالیبراسیون',
  192: 'بازیابیِ کالیبراسیون',
  199: 'بی‌علت',
};

/** Short second-line description under each ledger label (poetic register). */
export const COD_DESC: Record<number, string> = {
  101: 'تز تقریباً بلافاصله مرد (≤8 کندل)',
  102: 'فووِیا در بازه‌ی نگهداری تناقض دید',
  103: 'براکت به باند کلمپ شد',
  104: 'دامنه > 2.5×ATR',
  105: 'سکوت کامل تا سقف نگهداری',
  106: 'خروج اطلاعاتی دیر آمد',
  107: 'باز-ورود همسمت بعد از باخت',
  108: 'خروج با برخورد حد ضرر',
  109: 'هزینه‌ها حرکت را خوردند — عوارض ≥ 2× حرکت',
  190: '90+ کندل بدون باز شدن پوزیشن',
  191: 'کالیبراسیون فووِیا 60+ کندل ≤ 0.26 ماند',
  192: 'بازگشت کالیبراسیون به ≥ 1.0 پس از دوره‌ی 191',
  199: 'علت قابل شناسایی نبود',
};

/** Engine syndromes — synthetic certificates with no trade corpse (190..192). */
export const COD_SYNDROME = new Set<number>([190, 191, 192]);

export const COD_LIST = [101, 102, 103, 104, 105, 106, 107, 108, 109, 190, 191, 192, 199];

export function codFa(code: number): string {
  return COD_FA[code] ?? `COD ${code}`;
}

export function codDesc(code: number): string {
  return COD_DESC[code] ?? '';
}

/**
 * The code universe to render: the known table UNION every cod_XXX key
 * actually present in the ledgers — codes the engine adds later show up
 * without a dashboard redeploy (labeled via the codFa fallback).
 */
export function codUniverse(ledgers: Array<Record<string, number> | null | undefined>): number[] {
  const set = new Set<number>(COD_LIST);
  for (const l of ledgers) {
    if (!l) continue;
    for (const k of Object.keys(l)) {
      const m = /^cod_(\d+)$/.exec(k);
      if (m) set.add(Number(m[1]));
    }
  }
  return [...set].sort((a, b) => a - b);
}

/** Exit reasons (trade close / echo proposal). */
export const EXIT_FA: Record<string, string> = {
  thesis_decay: 'میرایش تز',
  opposing_focus: 'تمرکز مخالف',
  silence_timeout: 'اتمام سکوت',
  sl: 'حد ضرر',
  tp: 'حد سود',
  shock: 'شوک',
  maestro_force: 'بستن اجباری',
  restart_settlement: 'تسویه‌ی ری‌استارت',
  restart_seal: 'مهر ری‌استارت',
};
export function exitFa(v: unknown): string {
  if (v === null || v === undefined || v === '') return '—';
  const k = String(v);
  return EXIT_FA[k] ?? k;
}

/** Maestro halt reasons. */
export const HALT_FA: Record<string, string> = {
  daily_loss: 'ضرر روزانه',
  tilt: 'تیلت',
};
export function haltFa(v: unknown): string {
  if (v === null || v === undefined || v === '') return '—';
  const k = String(v);
  return HALT_FA[k] ?? k;
}

/** Fovea streams (v2.1 VRC core: 5 directional VRC terms + 2 regime judges). */
export const STREAM_FA: Record<string, string> = {
  xfer: 'انتقال-پاسخ',
  absorb: 'جذب',
  mom: 'ادامه‌داری',
  imb: 'فشار صف',
  rev: 'بازگشت',
  vol: 'نوسان',
  liq: 'نقدشوندگی',
};

/** fovea.debug keys. */
export const DEBUG_FA: Record<string, string> = {
  flow_norm: 'جریان نرمال',
  beta_bps: 'بتا (bps)',
  beta_eff: 'کارایی انتقال',
  score: 'امتیاز VRC',
  z: 'z امتیاز',
  cal_ratio: 'نسبت کالیبراسیون',
  cal_n: 'نمونه‌های کالیبراسیون',
  e_move_bps: 'حرکت مورد انتظار (bps)',
  wfrac: 'وزن تطبیقی شاهدها',
  payoff: 'بازپرداخت شاهدها',
  vol_pct: 'نوسان (صدک)',
  liq_pct: 'نقدشوندگی (صدک)',
  atr_now: 'ATR',
};

/** Signal-list filter groups. */
export interface SignalGroup {
  key: string;
  label: string;
  match: (t: string) => boolean;
}
export const SIGNAL_GROUPS: SignalGroup[] = [
  { key: 'all', label: 'همه', match: () => true },
  { key: 'gate', label: 'ورود/خروج', match: (t) => t.startsWith('gate.') },
  { key: 'fovea', label: 'فووِیا', match: (t) => t.startsWith('fovea.') },
  { key: 'trigger', label: 'تریگر', match: (t) => t.startsWith('trigger.') },
  { key: 'echo', label: 'اکو', match: (t) => t.startsWith('echo.') },
  { key: 'breath', label: 'نفس', match: (t) => t.startsWith('breath.') },
  { key: 'coroner', label: 'قانونی', match: (t) => t.startsWith('coroner.') },
  { key: 'immune', label: 'ایمنی', match: (t) => t.startsWith('immune.') },
  { key: 'maestro', label: 'ماسترو', match: (t) => t.startsWith('maestro.') },
];
