'use client';

import type { EventResponse, MatchDetailResponse } from '@/lib/types';
import { getEventIcon, getEventLabel, getEventColor } from '@/lib/utils';
import { cn } from '@/lib/utils';
import { Card, CardContent } from '@/components/ui/card';
import { Clock, ShieldAlert, RefreshCw } from 'lucide-react';

export function MatchTimelineTab({ match }: { match: MatchDetailResponse }) {
  const eventos = (match.eventos ?? []).slice().sort((a, b) => a.minuto - b.minuto);

  if (eventos.length === 0) {
    return (
      <Card className="glass">
        <CardContent className="p-12 text-center">
          <Clock className="w-10 h-10 text-slate-600 mx-auto mb-3" />
          <p className="text-slate-400">
            No hay eventos registrados aún
            <br />
            <span className="text-xs text-slate-500">El minuto a minuto aparecerá una vez comience el partido.</span>
          </p>
        </CardContent>
      </Card>
    );
  }

  return (
    <Card className="overflow-hidden">
      <CardContent className="p-0">
        <div className="relative px-4 py-6 border border-slate-800/60 rounded-xl bg-slate-900/50">
          {/* Línea central */}
          <div className="absolute inset-0 w-0.5 bg-slate-700/50 left-[50px] -translate-x-1/2" />

          {eventos.map((event, i) => {
            const isHome = event.origen === 'local';
            const lado = isHome ? 'left' : 'right';
            const ladoOpuesto = isHome ? 'right' : 'left';
            const esUltimo = i === eventos.length - 1;
            return (
              <div
                key={`tl-${event.nro_evento}-${i}`}
                className="relative mb-8"
              >
                {/* Minuto en el centro */}
                <div className="absolute left-1/2 -translate-x-1/2 z-10 flex h-6 w-6 items-center justify-center rounded-full bg-slate-900 border border-slate-700 text-[10px] font-bold text-slate-400 shadow">
                  {event.minuto}'
                </div>

                {/* Contenido del evento (lateral) */}
                <div className={cn('flex w-1/2 px-4', lado === 'left' ? 'items-end justify-end' : 'items-start justify-start')}>
                  <div
                    className={cn(
                      'flex items-center gap-3 rounded-lg border p-2 min-w-[150px] max-w-[200px] text-sm shadow',
                      lado === 'left'
                        ? 'border-r-0 rounded-r-none bg-slate-800/60'
                        : 'border-l-0 rounded-l-none bg-slate-800/60',
                    )}
                  >
                    <span className="text-lg">{getEventIcon(event.tipo)}</span>
                    <div>
                      <div className={cn('font-medium text-white', getEventColor(event.tipo))}>
                        {event.descripcion}
                      </div>
                      <div className="text-[10px] text-slate-400">
                        {getEventLabel(event.tipo)} · {isHome ? 'Local' : 'Visitante'}
                      </div>
                    </div>
                  </div>
                </div>

                {/* Conector hacia la línea central */}
                <div className={cn('absolute top-[22px] w-12 h-0.5 bg-slate-700', lado === 'left' ? 'right-[50px]' : 'left-[50px]')} />
              </div>
            );
          })}

          {/* Tope inferior de la línea */}
          <div className="absolute bottom-[120px] left-1/2 -translate-x-1/2 w-0.5 bg-slate-700/50 h-[60px]" />
        </div>
      </CardContent>
    </Card>
  );
}
