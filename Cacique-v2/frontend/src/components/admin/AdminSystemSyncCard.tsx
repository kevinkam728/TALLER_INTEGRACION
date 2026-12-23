'use client';

import type { AdminSyncResponse } from '@/lib/types';
import { Button } from '@/components/ui/button';
import { cn } from '@/lib/utils';
import { Calendar, RefreshCw, Zap } from 'lucide-react';

export type SyncAction = 'pending' | 'daily';
export type SyncFeedback =
  | { type: 'ok'; result: AdminSyncResponse }
  | { type: 'error'; text: string };

interface Props {
  loading: boolean;
  action: SyncAction | null;
  feedback: SyncFeedback | null;
  onRefresh: () => void;
  onRun: (kind: SyncAction) => void;
}

export function AdminSystemSyncCard({ loading, action, feedback, onRefresh, onRun }: Props) {
  return (
    <div className="min-w-0 bg-slate-950/65 backdrop-blur-md border border-white/[0.08] rounded-xl">
      <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between px-5 py-4 border-b border-slate-800">
        <div className="min-w-0">
          <p className="text-[11px] uppercase tracking-[0.16em] text-slate-400">
            Acciones de sistema
          </p>
          <p className="text-xs text-slate-400 mt-1">
            Ejecutan sincronizaciones reales contra ESPN y la base de datos.
          </p>
        </div>
        <Button
          variant="outline"
          size="sm"
          onClick={onRefresh}
          disabled={loading || action !== null}
          className="flex-shrink-0"
        >
          <RefreshCw
            className={cn('w-4 h-4', loading && 'animate-spin')}
            strokeWidth={1.5}
            aria-hidden="true"
          />
          Actualizar
        </Button>
      </div>
      <div className="px-5 py-4 space-y-4">
        <div className="flex flex-wrap gap-2">
          <Button
            onClick={() => onRun('pending')}
            isLoading={action === 'pending'}
            disabled={action !== null}
          >
            <Zap className="w-4 h-4" strokeWidth={1.5} aria-hidden="true" />
            Ejecutar lote de enriquecimiento
          </Button>
          <Button
            variant="secondary"
            onClick={() => onRun('daily')}
            isLoading={action === 'daily'}
            disabled={action !== null}
          >
            <Calendar className="w-4 h-4" strokeWidth={1.5} aria-hidden="true" />
            Sincronizar jornada
          </Button>
        </div>

        {action && (
          <p className="text-xs text-slate-400">
            {action === 'pending'
              ? 'Ejecutando lote de enriquecimiento pendiente...'
              : 'Sincronizando la jornada de hoy...'}{' '}
            Esto puede demorar unos segundos.
          </p>
        )}

        {feedback && (
          <div
            role="status"
            className={cn(
              'rounded-md border px-4 py-3 text-xs space-y-2',
              feedback.type === 'ok'
                ? 'bg-emerald-400/10 border-emerald-500/25'
                : 'bg-red-500/10 border-red-500/25'
            )}
          >
            {feedback.type === 'ok' ? (
              <>
                <div className="flex flex-wrap items-center gap-x-3 gap-y-1">
                  <span className="font-medium text-emerald-400">
                    {feedback.result.mensaje}
                  </span>
                  <span className="text-slate-300 tabular-nums">
                    Candidatos: {feedback.result.candidatos}
                  </span>
                  <span className="text-emerald-400 tabular-nums">
                    Enriquecidos: {feedback.result.enriquecidos}
                  </span>
                  <span
                    className={cn(
                      'tabular-nums',
                      feedback.result.errores.length > 0
                        ? 'text-red-400'
                        : 'text-slate-300'
                    )}
                  >
                    Errores: {feedback.result.errores.length}
                  </span>
                  <span className="text-[11px] text-slate-400 tabular-nums">
                    Procesados: {feedback.result.partido_procesados}
                  </span>
                </div>
                {feedback.result.errores.length > 0 && (
                  <ul className="list-disc pl-4 space-y-1 text-red-400 max-h-28 overflow-y-auto break-words">
                    {feedback.result.errores.map((msg, idx) => (
                      <li key={`${idx}-${msg}`}>{msg}</li>
                    ))}
                  </ul>
                )}
              </>
            ) : (
              <p className="text-red-400 break-words">{feedback.text}</p>
            )}
          </div>
        )}
      </div>
    </div>
  );
}
