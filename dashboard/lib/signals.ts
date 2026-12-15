// Short Persian summaries per signal topic.
import type { Signal } from './types';
import { fmtDec, fmtInt, fmtQty, fmtSigned } from './format';
import { exitFa, haltFa } from './labels';

export type SumTone = 'teal' | 'up' | 'down' | 'warn' | 'muted';
export interface SignalSummary {
  tone: SumTone;
  text: string;
}

const sideFa = (v: unknown): string => (v === 'short' ? 'شورت' : v === 'long' ? 'لانگ' : '');

export function summarizeSignal(sig: Signal, fmtP: (v: unknown) => string): SignalSummary {
  const b = (sig.body ?? {}) as Record<string, unknown>;
  const topic = sig.topic ?? '';
  const g = (k: string): unknown => b[k];

  switch (topic) {
    case 'fovea.detection':
      return { tone: 'teal', text: `${sideFa(g('side'))} · فوکوس ${fmtDec(g('focus'))} · انسجام ${fmtDec(g('coherence'))} · شفافیت ${fmtDec(g('clarity'))}` };

    case 'fovea.conflict': {
      const sides = Array.isArray(b.sides) ? b.sides.length : fmtInt(g('sides'));
      return { tone: 'teal', text: `تعارض جریان‌ها در ${sides} سمت` };
    }

    case 'trigger.proposal':
      return { tone: 'warn', text: `${sideFa(g('side'))} · مطلوبیت ${fmtDec(g('desirability'))} · ${fmtInt(g('detections'))} تشخیص` };

    case 'echo.proposal':
      return { tone: 'teal', text: `${exitFa(g('reason'))} · پشتیبانی ${fmtDec(g('support'))}` };

    case 'breath.brackets':
      return {
        tone: 'muted',
        text: `SL ${fmtP(g('sl'))} · TP ${fmtP(g('tp'))}${b.migrations ? ` · ${fmtInt(b.migrations)} مهاجرت` : ''}${b.forced ? ' · اجباری' : ''}`,
      };

    case 'breath.hit':
      return g('kind') === 'sl'
        ? { tone: 'down', text: `برخورد حد ضرر @ ${fmtP(g('price'))}` }
        : { tone: 'up', text: `برخورد حد سود @ ${fmtP(g('price'))}` };

    case 'breath.alarm':
      return { tone: 'warn', text: `TR ${fmtDec(g('tr'))} = ${fmtDec(g('multiple'))}× ATR` };

    case 'gate.opened':
      return { tone: g('side') === 'short' ? 'down' : 'up', text: `${sideFa(g('side'))} @ ${fmtP(g('entry_price'))} · مقدار ${fmtQty(g('qty'))}` };

    case 'gate.closed': {
      const pnl = g('pnl');
      const tone: SumTone = typeof pnl === 'number' ? (pnl < 0 ? 'down' : 'up') : 'muted';
      return { tone, text: `${exitFa(g('exit_reason'))} · ${fmtSigned(pnl)} (${fmtDec(g('pnl_r'))}R) · ${fmtInt(g('bars_held'))} کندل` };
    }

    case 'gate.rejected':
      return { tone: 'warn', text: `رد: ${String(g('reason') ?? '—')}` };

    case 'coroner.cod': {
      const sec = Array.isArray(b.secondary) ? ` +${b.secondary.join(' +')}` : '';
      return { tone: 'down', text: `COD ${fmtInt(g('primary'))}${sec} · ${exitFa(g('exit_reason'))} · ${fmtSigned(g('pnl'))}` };
    }

    case 'maestro.halt':
      return { tone: 'down', text: `هالت: ${haltFa(g('reason'))}` };

    default: {
      // Defensive path for payloads not covered above
      // (immune.alert, immune.antibody, coroner.alert, maestro.resume, maestro.patch, ...).
      const entries = Object.entries(b)
        .filter(([, v]) => v !== null && v !== undefined)
        .slice(0, 3);
      const text = entries.length
        ? entries.map(([k, v]) => `${k}=${typeof v === 'number' ? fmtDec(v) : String(v)}`).join(' · ')
        : '—';
      const tone: SumTone = topic.startsWith('immune.') || topic.startsWith('coroner.')
        ? 'down'
        : topic.startsWith('maestro.')
          ? 'warn'
          : 'muted';
      return { tone, text };
    }
  }
}
