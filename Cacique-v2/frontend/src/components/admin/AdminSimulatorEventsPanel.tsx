'use client';

import { useState } from 'react';
import type { BackendSimulatorStatusResponse, MatchDetailResponse } from '@/lib/types';
import { Button } from '@/components/ui/button';
import { cn, getEventIcon, getEventLabel, getTeamsFromJuega } from '@/lib/utils';
import type { SimulatorEventType, SimulatorSide } from '@/components/admin/useAdminSimulator';
import { Zap } from 'lucide-react';

interface Props {
  detail: MatchDetailResponse | null;
  status: BackendSimulatorStatusResponse | null;
  busy: string | null;
  finished: boolean;
  onInject: (tipo: SimulatorEventType, origen: SimulatorSide) => void;
}

export function AdminSimulatorEventsPanel({ detail, status, busy, finished, onInject }: Props) {
  const [origen, setOrigen] = useState<SimulatorSide>('local');
  const { local, visitante } = getTeamsFromJuega(detail?.juega);
  const events = (detail?.eventos?.length ? detail.eventos : status?.events ?? [])
    .map((ev) => ({
      tipo: ev.tipo,
      descripcion: ev.descripcion,
      minuto: ev.minuto ?? 0,
      origen: ev.origen,
      nro_evento: ev.nro_evento ?? 0,
    }))
    .sort((a, b) => b.minuto - a.minuto || b.nro_evento - a.nro_evento);

  const disabled = busy !== null || finished;

  return (
    <div className="bg-slate-950/65 backdrop-blur-md border border-white/[0.08] rounded-xl">
      <div className="px-5 py-4 space-y-3">
        <div className="flex flex-wrap items-center gap-2">
          <span className="text-[11px] font-medium text-slate-400 uppercase tracking-[0.16em] mr-1">
            Equipo
          </span>
          <div className="inline-flex rounded-md border border-slate-800 overflow-hidden">
            {(['local', 'visitante'] as const).map((side) => (
              <button
                key={side}
                type="button"
                onClick={() => setOrigen(side)}
                disabled={disabled}
                className={cn(
                  'px-3 py-1.5 text-xs font-medium transition-colors max-w-[140px] truncate border-r border-slate-800 last:border-r-0',
                  origen === side
                    ? 'bg-emerald-500/10 text-emerald-400'
                    : 'text-slate-400 hover:text-white hover:bg-slate-800/70'
                )}
              >
                {side === 'local' ? local?.nombre || 'Local' : visitante?.nombre || 'Visitante'}
              </button>
            ))}
          </div>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <Button size="sm" onClick={() => onInject('gol', origen)} disabled={disabled} className="gap-1.5">
            <Zap className="w-3.5 h-3.5" strokeWidth={1.5} aria-hidden="true" /> Gol
          </Button>
          <Button
            size="sm"
            variant="outline"
            onClick={() => onInject('tarjeta_amarilla', origen)}
            disabled={disabled}
            className="gap-1.5 text-amber-400 border-amber-500/40 hover:bg-amber-500/10"
          >
            <span className="inline-block w-2.5 h-3.5 rounded-[2px] bg-amber-500" /> Amarilla
          </Button>
          <Button
            size="sm"
            variant="outline"
            onClick={() => onInject('tarjeta_roja', origen)}
            disabled={disabled}
            className="gap-1.5 text-red-400 border-red-500/40 hover:bg-red-500/10"
          >
            <span className="inline-block w-2.5 h-3.5 rounded-[2px] bg-red-500" /> Roja
          </Button>
        </div>

        <div className="pt-3 border-t border-slate-800">
          <div className="flex items-center justify-between mb-2">
            <span className="text-[11px] font-medium uppercase tracking-[0.16em] text-slate-400">
              Eventos recientes
            </span>
            <span className="text-[11px] text-slate-400 tabular-nums">
              {events.length} registrados
            </span>
          </div>
          {events.length === 0 ? (
            <p className="text-xs text-slate-400 py-3 text-center">
              Sin eventos aún. Inyectá uno o avanzá el tiempo.
            </p>
          ) : (
            <div className="max-h-56 overflow-y-auto">
              {events.slice(0, 12).map((ev, idx) => (
                <div
                  key={`${ev.minuto}-${ev.tipo}-${idx}`}
                  className="flex items-center gap-2.5 text-xs py-2 border-b border-slate-800 last:border-b-0"
                >
                  <span className="text-base flex-shrink-0">{getEventIcon(ev.tipo)}</span>
                  <span className="text-slate-400 font-mono w-8 flex-shrink-0 tabular-nums">
                    {ev.minuto}&apos;
                  </span>
                  <span
                    className="font-medium text-white truncate"
                    title={ev.descripcion}
                  >
                    {getEventLabel(ev.tipo)} · {ev.descripcion}
                  </span>
                  {ev.origen && (
                    <span
                      className={cn(
                        'ml-auto text-[10px] flex-shrink-0',
                        ev.origen === 'local' ? 'text-emerald-400' : 'text-slate-300'
                      )}
                    >
                      {ev.origen === 'local' ? 'L' : 'V'}
                    </span>
                  )}
                </div>
              ))}
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
