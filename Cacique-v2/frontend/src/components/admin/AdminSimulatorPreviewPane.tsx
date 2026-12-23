'use client';

import { useEffect, useState } from 'react';
import type { MatchBasicResponse, MatchDetailResponse } from '@/lib/types';
import { MatchCard } from '@/components/matches/MatchCard';
import { MatchTimelineTab } from '@/components/matches/MatchTimelineTab';
import { MatchStatsTab } from '@/components/matches/MatchStatsTab';
import { MatchLineupsTab } from '@/components/matches/MatchLineupsTab';
import { TabsProvider, TabsList, TabTrigger, TabContent } from '@/components/ui/tabs';
import { getMatchStatusLabel, getTeamsFromJuega } from '@/lib/utils';
import { BarChart3, Eye, Flag, Users } from 'lucide-react';

interface Props {
  match: MatchBasicResponse | null;
  detail: MatchDetailResponse | null;
}

export function AdminSimulatorPreviewPane({ match, detail }: Props) {
  const [showDetail, setShowDetail] = useState(false);
  const matchId = match?.id_partido ?? detail?.id_partido ?? null;

  useEffect(() => {
    void Promise.resolve().then(() => setShowDetail(false));
  }, [matchId]);

  if (!match && !detail) {
    return (
      <div className="bg-slate-950/65 backdrop-blur-md border border-white/[0.08] rounded-xl py-10 px-4 text-center">
        <Eye
          className="w-6 h-6 text-slate-400 mx-auto"
          strokeWidth={1.5}
          aria-hidden="true"
        />
        <p className="text-sm text-slate-300 mt-3">
          Elegí un partido demo o creá uno nuevo para ver la vista previa real.
        </p>
        <p className="text-xs text-slate-400 mt-1">
          La tarjeta y el detalle se sincronizan en tiempo real con el simulador.
        </p>
      </div>
    );
  }

  if (!showDetail) {
    const isLive = match?.estado === 'en_juego' || match?.estado === 'medio_tiempo';
    return (
      <div className="space-y-2">
        <div className="flex items-center justify-between px-1">
          <span className="text-[11px] font-medium uppercase tracking-[0.16em] text-slate-400">
            Vista previa real
          </span>
          <span className="text-[11px] text-slate-400">En Vivo &amp; Partidos</span>
        </div>
        {match && (
          <MatchCard
            match={match}
            isLive={isLive}
            onViewDetail={() => setShowDetail(true)}
          />
        )}
      </div>
    );
  }

  const { local, visitante } = getTeamsFromJuega(detail?.juega);

  return (
    <div className="space-y-3">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <button
          type="button"
          onClick={() => setShowDetail(false)}
          className="inline-flex items-center gap-1.5 text-xs font-medium text-slate-300 hover:text-white transition-colors"
        >
          ← Volver a tarjeta
        </button>
        {matchId != null && (
          <a
            href={`/matches/${matchId}`}
            target="_blank"
            rel="noreferrer"
            className="inline-flex items-center gap-1 text-xs font-medium text-emerald-400 hover:text-emerald-300 transition-colors"
          >
            Abrir página del partido ↗
          </a>
        )}
      </div>

      {!detail ? (
        <div className="bg-slate-950/65 backdrop-blur-md border border-white/[0.08] rounded-xl py-8 px-4 text-center text-sm text-slate-400">
          Cargando detalle del partido...
        </div>
      ) : (
        <>
          <div className="flex items-center justify-between gap-2 text-xs text-slate-400 px-1">
            <span>{getMatchStatusLabel(detail.estado).label}</span>
            <span>Minuto {detail.minuto_juego ?? 0}&apos;</span>
          </div>
          <div className="grid grid-cols-[minmax(0,1fr)_auto_minmax(0,1fr)] items-center gap-2 px-1">
            <span
              className="text-sm font-medium text-white text-right truncate"
              title={local?.nombre || 'Local'}
            >
              {local?.nombre || 'Local'}
            </span>
            <span className="text-3xl font-semibold tabular-nums tracking-tight text-white whitespace-nowrap px-2">
              {detail.resultado_local ?? 0} - {detail.resultado_visitante ?? 0}
            </span>
            <span
              className="text-sm font-medium text-white text-left truncate"
              title={visitante?.nombre || 'Visitante'}
            >
              {visitante?.nombre || 'Visitante'}
            </span>
          </div>

          <TabsProvider key={detail.id_partido} defaultValue="events">
            <TabsList className="w-full">
              <TabTrigger value="events" className="flex-1">
                <Flag className="w-4 h-4" strokeWidth={1.5} aria-hidden="true" /> Eventos
              </TabTrigger>
              <TabTrigger value="stats" className="flex-1">
                <BarChart3 className="w-4 h-4" strokeWidth={1.5} aria-hidden="true" /> Estadísticas
              </TabTrigger>
              <TabTrigger value="lineups" className="flex-1">
                <Users className="w-4 h-4" strokeWidth={1.5} aria-hidden="true" /> Alineaciones
              </TabTrigger>
            </TabsList>
            <TabContent value="events" className="mt-3">
              <MatchTimelineTab match={detail} />
            </TabContent>
            <TabContent value="stats" className="mt-3">
              <MatchStatsTab estadisticas={detail.estadisticas ?? []} equipos={detail.juega ?? []} />
            </TabContent>
            <TabContent value="lineups" className="mt-3">
              <MatchLineupsTab match={detail} />
            </TabContent>
          </TabsProvider>
        </>
      )}
    </div>
  );
}
