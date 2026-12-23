'use client';

import Link from 'next/link';
import type { MatchBasicResponse } from '@/lib/types';
import { Card, CardContent, CardFooter } from '@/components/ui/card';
import { Badge } from '@/components/ui/badge';
import { Avatar } from '@/components/ui/avatar';
import { cn, formatDate, formatTime, getMatchStatusLabel, getTeamsFromJuega } from '@/lib/utils';

interface MatchCardProps {
  match: MatchBasicResponse;
  isLive?: boolean;
  /** Si se provee, reemplaza la navegación por defecto a /matches/:id. */
  onViewDetail?: (match: MatchBasicResponse) => void;
}

export function MatchCard({ match, isLive = false, onViewDetail }: MatchCardProps) {
  const status = getMatchStatusLabel(match.estado);
  const { local, visitante } = getTeamsFromJuega(match.juega);
  const isPlaying = match.estado === 'en_juego' || match.estado === 'medio_tiempo';
  const probs = match.probabilities;
  const competitionLabel = match.competicion?.nombre || 'Liga';
  const homeName = local?.nombre || 'Local';
  const awayName = visitante?.nombre || 'Visitante';

  return (
    <Card className={cn('bg-stadium relative overflow-hidden', isLive && 'ring-1 ring-emerald-500/30')}>
      {isLive && (
        <div className="absolute top-0 left-0 right-0 h-0.5 bg-gradient-to-r from-emerald-500 to-blue-500 animate-pulse" />
      )}
      <CardContent className="pt-4 flex flex-col gap-3">
        {/* Meta superior: estado + competición */}
        <div className="flex items-center justify-between gap-2">
          <Badge variant={isPlaying ? 'success' : 'outline'} size="sm" dot={isPlaying}>
            {status.label}
          </Badge>
          <span className="text-xs text-slate-500 text-right truncate" title={competitionLabel}>
            {competitionLabel}
          </span>
        </div>

        {/* Fecha/hora separada del marcador central */}
        <div className="text-xs text-slate-500 text-center">
          {formatDate(match.hora_inicio)} · {formatTime(match.hora_inicio)}
        </div>

        {/* Equipos + marcador central */}
        <div className="grid grid-cols-[minmax(0,1fr)_auto_minmax(0,1fr)] items-start gap-2 sm:gap-3">
          {/* Home Team */}
          <div className="flex flex-col items-center gap-2 min-w-0">
            <Avatar
              src={local?.escudo_url}
              fallback={homeName.slice(0, 3).toUpperCase()}
              size="md"
              className="flex-shrink-0"
            />
            <p
              className="text-sm font-medium text-white text-center leading-snug break-words w-full"
              title={homeName}
            >
              {homeName}
            </p>
          </div>

          {/* Score / central */}
          <div className="flex flex-col items-center justify-center gap-1 min-w-[80px] px-1 text-center">
            {isPlaying || match.estado === 'finalizado' ? (
              <>
                <span className="text-2xl font-bold tabular-nums text-white whitespace-nowrap">
                  {match.resultado_local ?? 0} - {match.resultado_visitante ?? 0}
                </span>
                {isPlaying ? (
                  <span className="text-xs font-medium bg-emerald-500/20 text-emerald-400 px-2 py-0.5 rounded whitespace-nowrap">
                    {match.minuto_juego ?? 0}&apos;
                  </span>
                ) : (
                  <span className="text-xs text-slate-500">FT</span>
                )}
              </>
            ) : (
              <span className="text-sm font-medium text-slate-400">VS</span>
            )}
          </div>

          {/* Away Team */}
          <div className="flex flex-col items-center gap-2 min-w-0">
            <Avatar
              src={visitante?.escudo_url}
              fallback={awayName.slice(0, 3).toUpperCase()}
              size="md"
              className="flex-shrink-0"
            />
            <p
              className="text-sm font-medium text-white text-center leading-snug break-words w-full"
              title={awayName}
            >
              {awayName}
            </p>
          </div>
        </div>

        {/* Probabilidades (si están disponibles) */}
        {probs && (
          <div className="pt-3 border-t border-slate-800/50">
            <div className="flex items-center justify-between gap-2 text-xs mb-2">
              <span className="text-emerald-400 whitespace-nowrap">
                Local {(probs.prob_local * 100).toFixed(1)}%
              </span>
              <span className="text-amber-400 whitespace-nowrap">
                Empate {(probs.prob_empate * 100).toFixed(1)}%
              </span>
              <span className="text-blue-400 whitespace-nowrap">
                Visitante {(probs.prob_visitante * 100).toFixed(1)}%
              </span>
            </div>
            <div className="h-2 bg-slate-800 rounded-full overflow-hidden flex">
              <div
                className="probability-bar probability-bar-home"
                style={{ width: `${probs.prob_local * 100}%` }}
              />
              <div
                className="probability-bar probability-bar-draw"
                style={{ width: `${probs.prob_empate * 100}%` }}
              />
              <div
                className="probability-bar probability-bar-away"
                style={{ width: `${probs.prob_visitante * 100}%` }}
              />
            </div>
          </div>
        )}

        {/* Pie: enlace al detalle del partido */}
        <CardFooter className="pt-2 pb-2">
          <Link
            href={`/matches/${match.id_partido}`}
            className="w-full flex items-center justify-center gap-1.5 text-xs font-medium text-emerald-300 hover:text-emerald-400 hover:underline transition-colors"
            onClick={(e) => {
              if (onViewDetail) {
                e.preventDefault();
                onViewDetail(match);
                return;
              }
              // Navegar sin recargar si el enlace es a esta misma SPA
              e.preventDefault();
              window.location.href = `/matches/${match.id_partido}`;
            }}
          >
            Ver detalle
            <svg className="w-3 h-3" fill="none" stroke="currentColor" viewBox="0 0 24 24">
              <path
                strokeLinecap="round"
                strokeLinejoin="round"
                strokeWidth="2"
                d="M13 7l5 5m0 0l-5 5m5-5H6"
              />
            </svg>
          </Link>
        </CardFooter>
      </CardContent>
    </Card>
  );
}
