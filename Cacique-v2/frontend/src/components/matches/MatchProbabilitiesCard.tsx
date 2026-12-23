'use client';

import type { MatchDetailResponse } from '@/lib/types';
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card';
import { Badge } from '@/components/ui/badge';
import { Target } from 'lucide-react';
import { cn, formatProbability } from '@/lib/utils';

export function MatchProbabilitiesCard({ match }: { match: MatchDetailResponse }) {
  const probs = match.probabilities;
  const historial = match.historial;

  const latest = probs ?? (historial
    ? {
        prob_local: historial.prob_local,
        prob_empate: historial.prob_empate,
        prob_visitante: historial.prob_visitante,
      }
    : null);

  const totalWidth = 100;
  const localWidth = latest ? latest.prob_local * 100 : 0;
  const drawWidth = latest ? latest.prob_empate * 100 : 0;
  const awayWidth = latest ? latest.prob_visitante * 100 : 0;

  return (
    <Card className="overflow-hidden">
      <CardHeader>
        <CardTitle className="flex items-center gap-2">
          <Target className="w-4 h-4" />
          Probabilidades
        </CardTitle>
      </CardHeader>
      <CardContent className="pb-6">
        {!latest ? (
          <div className="h-32 flex flex-col items-center justify-center text-slate-500">
            <p>Sin probabilidades disponibles aún</p>
          </div>
        ) : (
          <>
            <div className="flex items-center justify-between gap-2 text-xs mb-3">
              <span className="text-emerald-400 font-medium">
                Local {formatProbability(latest.prob_local)}
              </span>
              <span className="text-amber-400 font-medium">
                Empate {formatProbability(latest.prob_empate)}
              </span>
              <span className="text-blue-400 font-medium">
                Visitante {formatProbability(latest.prob_visitante)}
              </span>
            </div>
            <div className="h-2.5 bg-slate-800 rounded-full overflow-hidden flex mb-1">
              <div className="probability-bar probability-bar-home bg-emerald-500" style={{ width: `${localWidth}%` }} />
              <div className="probability-bar probability-bar-draw bg-amber-500" style={{ width: `${drawWidth}%` }} />
              <div className="probability-bar probability-bar-away bg-blue-500" style={{ width: `${awayWidth}%` }} />
            </div>
            <div className="grid grid-cols-3 gap-4 mt-4 pt-4 border-t border-slate-800/50">
              <div className="text-center">
                <div className="text-[10px] text-slate-500 uppercase tracking-wider">Local</div>
                <div className="text-lg font-bold tabular-nums text-emerald-400">{formatProbability(latest.prob_local)}</div>
              </div>
              <div className="text-center">
                <div className="text-[10px] text-slate-500 uppercase tracking-wider">Empate</div>
                <div className="text-lg font-bold tabular-nums text-amber-400">{formatProbability(latest.prob_empate)}</div>
              </div>
              <div className="text-center">
                <div className="text-[10px] text-slate-500 uppercase tracking-wider">Visitante</div>
                <div className="text-lg font-bold tabular-nums text-blue-400">{formatProbability(latest.prob_visitante)}</div>
              </div>
            </div>
            <Badge variant="outline" size="sm" className="mt-3 text-[10px]">
              {latest.prob_local >= 0.45 ? 'Favorito: Local' : latest.prob_visitante >= 0.45 ? 'Favorito: Visitante' : 'Partido abierto'}
            </Badge>
          </>
        )}
      </CardContent>
    </Card>
  );
}
