'use client';

import { cn } from '@/lib/utils';
import {
  STAT_SECTIONS,
  computePassAccuracy,
  getStatLabel,
  isEditableStatKey,
  type EditableStatKey,
  type RawStatsPair,
  type StatsSide,
} from '@/lib/match-stats';
import { AdminSimulatorStatRow } from '@/components/admin/AdminSimulatorStatRow';
import type { StatsSaveState } from '@/components/admin/useAdminSimulator';

interface Props {
  stats: RawStatsPair | null;
  onUpdateStat: (side: StatsSide, key: EditableStatKey, value: number) => void;
  saveState: StatsSaveState;
  saveError: string | null;
}

export function AdminSimulatorStatsPanel({ stats, onUpdateStat, saveState, saveError }: Props) {
  if (!stats) {
    return (
      <div className="bg-slate-950/65 backdrop-blur-md border border-white/[0.08] rounded-xl py-8 px-4 text-center text-sm text-slate-400">
        Cargando estadísticas del partido...
      </div>
    );
  }

  const local = stats.local;
  const visitante = stats.visitante;
  const localPrecision = computePassAccuracy(local.pases, local.pases_precisos);
  const visitantePrecision = computePassAccuracy(visitante.pases, visitante.pases_precisos);

  const indicator =
    saveState === 'saving'
      ? { text: 'Guardando...', className: 'text-amber-400' }
      : saveState === 'saved'
        ? { text: 'Guardado ✓', className: 'text-emerald-400' }
        : saveState === 'error'
          ? { text: 'Error al guardar', className: 'text-red-400' }
          : null;

  return (
    <div className="bg-slate-950/65 backdrop-blur-md border border-white/[0.08] rounded-xl">
      <div className="px-5 py-4 space-y-3">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <p className="text-[11px] text-slate-400">
            Los cambios se guardan automáticamente en el partido demo.
          </p>
          <span
            role="status"
            className={cn('text-[11px] font-medium min-h-[16px]', indicator?.className)}
          >
            {indicator?.text}
          </span>
        </div>
        {saveState === 'error' && saveError && (
          <p
            role="alert"
            className="text-[11px] text-red-400 bg-red-500/10 border border-red-500/25 rounded-md px-2 py-1"
          >
            {saveError}
          </p>
        )}

        {STAT_SECTIONS.map((section) => (
          <div
            key={section.title}
            className="pt-3 border-t border-slate-800 first:border-0 first:pt-0"
          >
            <h3 className="mb-1 text-[11px] font-medium text-slate-400 uppercase tracking-[0.16em]">
              {section.title}
            </h3>
            <div>
              {section.keys.map((key) => {
                if (key === 'posesion') {
                  return (
                    <div key={key} className="space-y-2 py-2">
                      <div className="flex flex-wrap items-center justify-between gap-2">
                        <span className="text-xs font-medium text-slate-300">Posesión</span>
                        <div className="text-xs tabular-nums flex items-center gap-2">
                          <span className="text-emerald-400">Local {local.posesion.toFixed(1)}%</span>
                          <span className="text-slate-300">
                            Visitante {visitante.posesion.toFixed(1)}%
                          </span>
                        </div>
                      </div>
                      <div className="flex items-center gap-2">
                        <input
                          type="range"
                          min={0}
                          max={100}
                          step={1}
                          value={Math.round(local.posesion)}
                          aria-label="Posesión local"
                          onChange={(e) => onUpdateStat('local', 'posesion', Number(e.target.value))}
                          className="flex-1 accent-emerald-500"
                        />
                        <input
                          type="number"
                          min={0}
                          max={100}
                          step={0.1}
                          value={local.posesion}
                          aria-label="Posesión local (%)"
                          onChange={(e) => {
                            const parsed = e.target.value === '' ? 0 : Number(e.target.value);
                            onUpdateStat('local', 'posesion', Number.isFinite(parsed) ? parsed : 0);
                          }}
                          className="h-7 w-16 rounded-md border border-slate-800 bg-slate-900 px-1.5 text-center text-xs tabular-nums text-white focus:outline-none focus-visible:border-emerald-500 focus-visible:ring-1 focus-visible:ring-emerald-500/50"
                        />
                        <span className="text-xs text-slate-400">%</span>
                      </div>
                      <p className="text-[10px] text-slate-400">
                        El visitante se calcula automáticamente como 100 - local.
                      </p>
                    </div>
                  );
                }

                if (!isEditableStatKey(key)) {
                  return (
                    <div
                      key={key}
                      className="py-2 flex flex-wrap items-center justify-between gap-2 border-b border-slate-800 last:border-0"
                    >
                      <span className="text-xs font-medium text-slate-300">Precisión de pases</span>
                      <div className="flex items-center gap-3 text-xs tabular-nums">
                        <span className="text-emerald-400">Local {localPrecision.toFixed(1)}%</span>
                        <span className="text-slate-300">
                          Visitante {visitantePrecision.toFixed(1)}%
                        </span>
                      </div>
                    </div>
                  );
                }

                const isShotsOnTarget = key === 'remates_al_arco';
                const isAccuratePasses = key === 'pases_precisos';
                const quick = key === 'pases' || key === 'pases_precisos';
                return (
                  <AdminSimulatorStatRow
                    key={key}
                    label={getStatLabel(key)}
                    statKey={key}
                    localValue={local[key]}
                    visitanteValue={visitante[key]}
                    maxLocal={
                      isShotsOnTarget
                        ? local.remates_totales
                        : isAccuratePasses
                          ? local.pases
                          : undefined
                    }
                    maxVisitante={
                      isShotsOnTarget
                        ? visitante.remates_totales
                        : isAccuratePasses
                          ? visitante.pases
                          : undefined
                    }
                    quick={quick}
                    onChange={onUpdateStat}
                  />
                );
              })}
            </div>
          </div>
        ))}
      </div>
    </div>
  );
}
