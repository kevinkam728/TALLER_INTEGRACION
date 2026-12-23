'use client';

import type { BackendSimulatorStatusResponse, MatchDetailResponse } from '@/lib/types';
import { Button } from '@/components/ui/button';
import { cn, getTeamsFromJuega } from '@/lib/utils';
import { Flag, Pause, Play, RotateCcw, SkipForward, Square, Timer } from 'lucide-react';

interface Props {
  status: BackendSimulatorStatusResponse | null;
  detail: MatchDetailResponse | null;
  busy: string | null;
  onTick: (steps: number) => void;
  onHalftime: () => void;
  onFinish: () => void;
  onPause: () => void;
  onResume: () => void;
  onReset: () => void;
}

const STATUS_LABELS: Record<string, string> = {
  running: 'Auto-play activo',
  paused: 'Pausado',
  stopped: 'Finalizado',
};

export function AdminSimulatorControls({
  status,
  detail,
  busy,
  onTick,
  onHalftime,
  onFinish,
  onPause,
  onResume,
  onReset,
}: Props) {
  const { local, visitante } = getTeamsFromJuega(detail?.juega);
  const state = status?.state ?? null;
  const finished = state === 'stopped' || detail?.estado === 'finalizado';
  const hasContext = Boolean(status?.exists);
  const disabled = busy !== null;
  const actionDisabled = disabled || !hasContext || finished;
  const minute = status?.current_minute ?? detail?.minuto_juego ?? 0;
  const goalsLocal = detail?.resultado_local ?? status?.goals_local ?? 0;
  const goalsVisitante = detail?.resultado_visitante ?? status?.goals_visitante ?? 0;
  const tone =
    state === 'running'
      ? { dot: 'bg-emerald-400', text: 'text-emerald-400' }
      : state === 'paused'
        ? { dot: 'bg-amber-500', text: 'text-amber-400' }
        : { dot: 'bg-slate-500', text: 'text-slate-400' };

  return (
    <div className="bg-slate-950/65 backdrop-blur-md border border-white/[0.08] rounded-xl">
      <div className="px-5 py-4 space-y-3">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <span
            className={cn(
              'inline-flex items-center gap-1.5 text-[11px] font-medium uppercase tracking-[0.1em]',
              tone.text
            )}
          >
            <span className={cn('h-1.5 w-1.5 rounded-full', tone.dot)} aria-hidden="true" />
            {state ? STATUS_LABELS[state] || state : 'Sin iniciar'}
          </span>
          <span className="text-xs text-slate-400 flex items-center gap-1.5">
            <Timer className="w-3.5 h-3.5" strokeWidth={1.5} aria-hidden="true" /> Minuto {minute}&apos;
          </span>
        </div>

        <div className="grid grid-cols-[minmax(0,1fr)_auto_minmax(0,1fr)] items-center gap-2">
          <span
            className="text-sm font-medium text-white text-right truncate"
            title={local?.nombre || 'Local'}
          >
            {local?.nombre || 'Local'}
          </span>
          <span className="text-3xl font-semibold tabular-nums tracking-tight text-white whitespace-nowrap px-2">
            {goalsLocal} - {goalsVisitante}
          </span>
          <span
            className="text-sm font-medium text-white text-left truncate"
            title={visitante?.nombre || 'Visitante'}
          >
            {visitante?.nombre || 'Visitante'}
          </span>
        </div>

        <div className="flex flex-wrap items-center gap-2 pt-3 border-t border-slate-800">
          <Button size="sm" variant="outline" onClick={() => onTick(1)} disabled={actionDisabled}>
            <SkipForward className="w-3.5 h-3.5" strokeWidth={1.5} aria-hidden="true" /> +1&apos;
          </Button>
          <Button size="sm" variant="outline" onClick={() => onTick(5)} disabled={actionDisabled}>
            <SkipForward className="w-3.5 h-3.5" strokeWidth={1.5} aria-hidden="true" /> +5&apos;
          </Button>
          <Button
            size="sm"
            variant="outline"
            onClick={onHalftime}
            disabled={actionDisabled}
            className="gap-1.5"
          >
            <Flag className="w-3.5 h-3.5" strokeWidth={1.5} aria-hidden="true" /> Entretiempo
          </Button>
          <Button
            size="sm"
            variant="outline"
            onClick={onFinish}
            disabled={actionDisabled}
            className="gap-1.5"
          >
            <Square className="w-3.5 h-3.5" strokeWidth={1.5} aria-hidden="true" /> Finalizar
          </Button>
          {state === 'running' ? (
            <Button
              size="sm"
              variant="outline"
              onClick={onPause}
              disabled={disabled || !hasContext}
              className="gap-1.5"
            >
              <Pause className="w-3.5 h-3.5" strokeWidth={1.5} aria-hidden="true" /> Pausar auto
            </Button>
          ) : (
            <Button
              size="sm"
              variant="outline"
              onClick={onResume}
              disabled={actionDisabled}
              className="gap-1.5"
            >
              <Play className="w-3.5 h-3.5" strokeWidth={1.5} aria-hidden="true" /> Reanudar auto
            </Button>
          )}
          <Button
            size="sm"
            variant="ghost"
            onClick={onReset}
            disabled={disabled || !hasContext}
            className="gap-1.5 text-red-400 hover:text-red-400 hover:bg-red-500/10"
          >
            <RotateCcw className="w-3.5 h-3.5" strokeWidth={1.5} aria-hidden="true" /> Reiniciar
          </Button>
        </div>

        {!hasContext && !finished && (
          <p className="text-[11px] text-slate-400">
            Iniciá la simulación para habilitar +1&apos;, +5&apos;, entretiempo y finalizar. Podés
            editar estadísticas y alineaciones igualmente.
          </p>
        )}
      </div>
    </div>
  );
}
