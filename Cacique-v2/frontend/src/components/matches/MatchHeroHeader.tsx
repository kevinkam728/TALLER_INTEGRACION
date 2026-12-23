'use client';

import Link from 'next/link';
import { useState } from 'react';
import { format } from 'date-fns';
import { es } from 'date-fns/locale';
import { RefreshCw, Timer, Mic, ShieldAlert } from 'lucide-react';
import { api } from '@/lib/api';
import type { MatchDetailResponse } from '@/lib/types';
import { Card, CardContent } from '@/components/ui/card';
import { Button } from '@/components/ui/button';
import { Badge } from '@/components/ui/badge';
import { Avatar } from '@/components/ui/avatar';
import { cn } from '@/lib/utils';

export function MatchHeroHeader({
  match,
  onRefresh,
}: { match: MatchDetailResponse; onRefresh?: () => void }) {
  const [refreshing, setRefreshing] = useState(false);
  const [refreshFeedback, setRefreshFeedback] = useState<{ ok: boolean; message: string } | null>(null);

  const { local, visitante } = (match.juega ?? []).reduce(
    (acc, j) => {
      if (j.tipo === 'local') acc.local = j.equipo;
      if (j.tipo === 'visitante') acc.visitante = j.equipo;
      return acc;
    },
    { local: undefined as { nombre?: string; escudo_url?: string | null } | undefined, visitante: undefined as { nombre?: string; escudo_url?: string | null } | undefined }
  );

  const isLive = match.estado === 'en_juego' || match.estado === 'medio_tiempo';
  const statusLabel =
    match.estado === 'programado' ? 'Programado' : match.estado === 'en_juego' ? 'EN VIVO' : match.estado === 'medio_tiempo' ? 'Medio Tiempo' : match.estado === 'finalizado' ? 'Finalizado' : match.estado;

  // Fecha y hora en zona horaria Argentina (24 hs)
  const fechaAR = match.hora_inicio ? new Intl.DateTimeFormat('es-AR', {
    timeZone: 'America/Argentina/Buenos_Aires',
    day: '2-digit', month: '2-digit', year: 'numeric',
    hour: '2-digit', minute: '2-digit',
    hour12: false,
  }).format(new Date(match.hora_inicio)) : '';

  const competicion = match.competicion;

  const handleRefresh = async () => {
    setRefreshing(true);
    setRefreshFeedback(null);
    try {
      await api.refreshMatch(match.id_partido);
      setRefreshFeedback({ ok: true, message: 'Datos actualizados desde ESPN' });
      // Disparar callback para volver a hacer GET /api/matches/{id} y mostrar
      // los nuevos datos sin recargar la página.
      if (onRefresh) {
        await onRefresh();
      }
    } catch (err) {
      const detail = err instanceof Error && err.message ? err.message.trim() : '';
      const shortDetail = detail.length > 120 ? `${detail.slice(0, 117)}...` : detail;
      setRefreshFeedback({
        ok: false,
        message: shortDetail
          ? `No se pudieron actualizar los datos: ${shortDetail}`
          : 'No se pudieron actualizar los datos',
      });
    } finally {
      setRefreshing(false);
    }
  };

  return (
    <Card className="overflow-hidden">
      <CardContent className="p-0">
        <div className="px-6 pb-4 pt-4 sm:pt-6 sm:px-8">
          {/* Barra superior: volver + estado + conexión */}
          <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3 mb-3">
            <Link href="/" className="flex items-center gap-1.5 text-sm font-medium text-slate-300 hover:text-emerald-400 transition-colors">
              ← Volver a Partidos
            </Link>
            <div className="flex items-center gap-2">
              <Badge
                variant={isLive ? 'success' : 'outline'}
                className={cn(
                  isLive ? 'bg-emerald-500/20 text-emerald-400' : 'bg-slate-700 text-slate-300',
                  isLive && 'animate-pulse'
                )}
              >
                {statusLabel}{isLive && match.minuto_juego != null ? ` • ${match.minuto_juego}'` : ''}
              </Badge>
              {refreshFeedback && (
                <span
                  className={`max-w-[160px] sm:max-w-[260px] truncate text-xs font-medium ${
                    refreshFeedback.ok ? 'text-emerald-400' : 'text-rose-400'
                  }`}
                  title={refreshFeedback.message}
                >
                  {refreshFeedback.message}
                </span>
              )}
              {onRefresh && (
                <Button
                  onClick={handleRefresh}
                  disabled={refreshing}
                  variant="outline"
                  size="sm"
                  className="text-slate-300 hover:text-emerald-400 border-slate-600 hover:border-emerald-500 gap-2"
                >
                  {refreshing ? (
                    <RefreshCw className="w-3 h-3 animate-spin" />
                  ) : (
                    <RefreshCw className="w-3 h-3" />
                  )}
                  Actualizar datos
                </Button>
              )}
            </div>
          </div>

          {/* Competición */}
          {competicion && (
            <div className="flex items-center gap-2 mb-3">
              {competicion.logo_url && (
                <img src={competicion.logo_url} alt="" className="h-6 w-6 rounded object-contain" />
              )}
              <span className="text-sm font-semibold text-white truncate">{competicion.nombre}</span>
            </div>
          )}

          {/* Fecha / hora / estadio / árbitro */}
          <div className="flex items-center gap-2 text-xs text-slate-400 mb-4">
            {fechaAR && <span>{fechaAR}</span>}
            {match.arbitro && (
              <>
                <span className="mx-1">·</span>
                <Mic className="w-3 h-3" /> {match.arbitro}
              </>
            )}
            {match.jornada && (
              <>
                <span className="mx-1">·</span>
                <span>{match.jornada}</span>
              </>
            )}
          </div>

          {/* Equipos + marcador */}
          <div className="flex items-center justify-between px-6 sm:px-8">
            <div className="flex items-center gap-3">
              <Avatar src={local?.escudo_url} fallback={local?.nombre?.slice(0, 3).toUpperCase() || 'L'} size="lg" />
              <div>
                <h2 className="text-xl font-bold text-white truncate">{local?.nombre || 'Local'}</h2>
              </div>
            </div>

            <div className="flex flex-col items-center gap-1">
              <span className="text-5xl font-bold tabular-nums text-white font-mono">
                {match.resultado_local ?? 0} - {match.resultado_visitante ?? 0}
              </span>
              {!isLive && match.estado === 'finalizado' && (
                <span className="text-xs text-slate-500">FT</span>
              )}
            </div>

            <div className="flex items-center gap-3">
              <div>
                <h2 className="text-xl font-bold text-white truncate">{visitante?.nombre || 'Visitante'}</h2>
              </div>
              <Avatar src={visitante?.escudo_url} fallback={visitante?.nombre?.slice(0, 3).toUpperCase() || 'V'} size="lg" />
            </div>
          </div>
        </div>
      </CardContent>
    </Card>
  );
}
