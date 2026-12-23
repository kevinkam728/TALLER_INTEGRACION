'use client';

import type { EditableStatKey, StatsSide } from '@/lib/match-stats';

interface Props {
  label: string;
  statKey: EditableStatKey;
  localValue: number;
  visitanteValue: number;
  maxLocal?: number;
  maxVisitante?: number;
  quick?: boolean;
  onChange: (side: StatsSide, key: EditableStatKey, value: number) => void;
}

const SIDE_LABEL: Record<StatsSide, string> = { local: 'L', visitante: 'V' };
const SIDE_COLOR: Record<StatsSide, string> = { local: 'text-emerald-400', visitante: 'text-slate-300' };

export function AdminSimulatorStatRow({
  label,
  statKey,
  localValue,
  visitanteValue,
  maxLocal,
  maxVisitante,
  quick = false,
  onChange,
}: Props) {
  const renderSide = (side: StatsSide) => {
    const value = side === 'local' ? localValue : visitanteValue;
    const max = side === 'local' ? maxLocal : maxVisitante;
    const atMax = max != null && value >= max;
    const setValue = (next: number) => onChange(side, statKey, next);

    return (
      <div key={side} className="flex items-center gap-1">
        <span
          className={`w-3 text-[10px] font-bold ${SIDE_COLOR[side]}`}
          title={side === 'local' ? 'Local' : 'Visitante'}
        >
          {SIDE_LABEL[side]}
        </span>
        <button
          type="button"
          aria-label={`Restar ${label} ${side}`}
          onClick={() => setValue(value - 1)}
          disabled={value <= 0}
          className="h-6 w-6 rounded-md border border-slate-800 text-xs text-slate-300 hover:bg-slate-800 disabled:opacity-40 disabled:cursor-not-allowed"
        >
          -1
        </button>
        <input
          type="number"
          min={0}
          max={max}
          step={1}
          value={value}
          aria-label={`${label} ${side}`}
          onChange={(e) => {
            const parsed = e.target.value === '' ? 0 : Number(e.target.value);
            setValue(Number.isFinite(parsed) ? parsed : 0);
          }}
          className="h-6 w-12 rounded-md border border-slate-800 bg-slate-900 px-1 text-center text-xs tabular-nums text-white focus:outline-none focus-visible:border-emerald-500 focus-visible:ring-1 focus-visible:ring-emerald-500/50"
        />
        <button
          type="button"
          aria-label={`Sumar ${label} ${side}`}
          onClick={() => setValue(value + 1)}
          disabled={atMax}
          className="h-6 w-6 rounded-md border border-slate-800 text-xs text-slate-300 hover:bg-slate-800 disabled:opacity-40 disabled:cursor-not-allowed"
        >
          +1
        </button>
        {quick && (
          <>
            <button
              type="button"
              onClick={() => setValue(value + 10)}
              disabled={atMax}
              className="h-6 rounded-md border border-slate-800 px-1.5 text-[10px] text-slate-300 hover:bg-slate-800 disabled:opacity-40 disabled:cursor-not-allowed"
            >
              +10
            </button>
            <button
              type="button"
              onClick={() => setValue(value + 50)}
              disabled={atMax}
              className="h-6 rounded-md border border-slate-800 px-1.5 text-[10px] text-slate-300 hover:bg-slate-800 disabled:opacity-40 disabled:cursor-not-allowed"
            >
              +50
            </button>
          </>
        )}
      </div>
    );
  };

  return (
    <div className="py-2 border-b border-slate-800 last:border-0">
      <div className="mb-1 flex items-center justify-between gap-2">
        <span className="text-xs font-medium text-slate-300">{label}</span>
        {maxLocal != null && maxVisitante != null && (
          <span className="text-[10px] text-slate-400">máx. según coherencia</span>
        )}
      </div>
      <div className="grid grid-cols-1 sm:grid-cols-2 gap-1.5">
        {renderSide('local')}
        {renderSide('visitante')}
      </div>
    </div>
  );
}
