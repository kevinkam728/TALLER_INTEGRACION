'use client';

import { useState, useEffect, useRef, Suspense } from 'react';
import { useParams } from 'next/navigation';
import { api } from '@/lib/api';
import { useWS } from '@/lib/ws-context';
import type {
  MatchDetailResponse,
  WSMessage,
  WSSnapshot,
  WSMatchUpdate,
  WSMatchEvent,
  WSProbabilityUpdate,
  WSMatchStats,
  WSMatchLineups,
} from '@/lib/types';
import { Card, CardHeader, CardTitle, CardContent } from '@/components/ui/card';
import { Button } from '@/components/ui/button';
import { Badge } from '@/components/ui/badge';
import { Skeleton } from '@/components/ui/skeleton';
import { ChevronLeft } from 'lucide-react';
import { MatchHeroHeader } from '@/components/matches/MatchHeroHeader';
import { MatchProbabilitiesCard } from '@/components/matches/MatchProbabilitiesCard';
import { MatchTimelineTab } from '@/components/matches/MatchTimelineTab';
import { MatchStatsTab } from '@/components/matches/MatchStatsTab';
import { MatchLineupsTab } from '@/components/matches/MatchLineupsTab';
import { MatchContextTab } from '@/components/matches/MatchContextTab';
import { TabsProvider, TabsList, TabTrigger, TabContent } from '@/components/ui/tabs';
import { Flag, ShieldCheck, Target, Users, BarChart3 } from 'lucide-react';

function mergeMatchDetailPartial(
  prev: MatchDetailResponse | null,
  incoming: Partial<MatchDetailResponse>
): MatchDetailResponse | null {
  if (!prev) return incoming as MatchDetailResponse;
  const definedIncoming = Object.fromEntries(
    Object.entries(incoming).filter(([, value]) => value !== undefined)
  ) as Partial<MatchDetailResponse>;
  const incomingJuega =
    Array.isArray(definedIncoming.juega) && definedIncoming.juega.length > 0
      ? definedIncoming.juega
      : undefined;
  return {
    ...prev,
    ...definedIncoming,
    juega: incomingJuega ?? prev.juega ?? [],
    competicion: definedIncoming.competicion ?? prev.competicion,
    eventos: definedIncoming.eventos ?? prev.eventos ?? [],
    historial: definedIncoming.historial !== undefined ? definedIncoming.historial : prev.historial,
    probabilities: definedIncoming.probabilities ?? prev.probabilities,
  };
}

function MatchDetailContent() {
  const params = useParams();
  const idPartido = parseInt(params.id as string);
  const [match, setMatch] = useState<MatchDetailResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [activeTab, setActiveTab] = useState('events');
  const { matchConnected, connectMatch, disconnectMatch } = useWS();

  // Ref con el timestamp del último mensaje WS aplicado. Evita que un mensaje
  // viejo (p. ej. minuto 19) pisé un estado más nuevo (minuto 20) cuando los
  // mensajes llegan desordenados por red o por reintentos del worker.
  const lastUpdateTs = useRef<number>(0);

  useEffect(() => {
    fetchMatch();

    const handleWSMessage = (msg: WSMessage) => {
      // Stats/lineups pueden llegar en el mismo instante que un match_update;
      // no deben descartarse por el guard monotónico.
      const esActualizacionDetalle = msg.type === 'match_stats' || msg.type === 'match_lineups';
      const msgTs = Date.now();
      if (!esActualizacionDetalle) {
        if (msgTs < lastUpdateTs.current) return; // ignorar mensajes viejos
        lastUpdateTs.current = msgTs;
      }

      if (msg.type === 'snapshot') {
        const snapshot = msg as WSSnapshot;
        setMatch((prev) => {
          const basePatch = snapshot.match as Partial<MatchDetailResponse>;
          const patch: Partial<MatchDetailResponse> = { ...basePatch };
          if (Array.isArray(snapshot.events)) patch.eventos = snapshot.events;
          if (snapshot.probabilities && typeof snapshot.probabilities.prob_local === 'number') {
            patch.probabilities = {
              prob_local: snapshot.probabilities.prob_local,
              prob_empate: snapshot.probabilities.prob_empate,
              prob_visitante: snapshot.probabilities.prob_visitante,
            };
          }
          if (Array.isArray(snapshot.estadisticas)) patch.estadisticas = snapshot.estadisticas;
          if (snapshot.alineaciones !== undefined) patch.alineaciones = snapshot.alineaciones;
          return mergeMatchDetailPartial(prev, patch);
        });
      } else if (msg.type === 'match_stats') {
        const statsMsg = msg as WSMatchStats;
        if (statsMsg.match_id !== idPartido) return;
        setMatch((prev) => {
          if (!prev) return prev;
          const patch: Partial<MatchDetailResponse> = {};
          if (Array.isArray(statsMsg.estadisticas)) patch.estadisticas = statsMsg.estadisticas;
          if (statsMsg.match) {
            Object.assign(patch, statsMsg.match as Partial<MatchDetailResponse>);
          }
          return mergeMatchDetailPartial(prev, patch);
        });
      } else if (msg.type === 'match_lineups') {
        const lineupsMsg = msg as WSMatchLineups;
        if (lineupsMsg.match_id !== idPartido) return;
        setMatch((prev) => {
          if (!prev) return prev;
          const patch: Partial<MatchDetailResponse> = {};
          if (lineupsMsg.alineaciones !== undefined) patch.alineaciones = lineupsMsg.alineaciones;
          if (lineupsMsg.match) {
            Object.assign(patch, lineupsMsg.match as Partial<MatchDetailResponse>);
          }
          return mergeMatchDetailPartial(prev, patch);
        });
      } else if (msg.type === 'match_update') {
        const update = msg as WSMatchUpdate;
        setMatch((prev) => mergeMatchDetailPartial(prev, update.match as Partial<MatchDetailResponse>));
      } else if (msg.type === 'match_event') {
        const eventMsg = msg as WSMatchEvent;
        if (eventMsg.match_id != null && eventMsg.match_id !== idPartido) return;
        const ev = eventMsg.event;
        setMatch((prev) => {
          if (!prev) return prev;
          const prevEvents = Array.isArray(prev.eventos) ? prev.eventos : [];
          const alreadyExists = prevEvents.some(
            (e) => e.nro_evento === ev.nro_evento && e.descripcion === ev.descripcion
          );
          return mergeMatchDetailPartial(prev, {
            minuto_juego: ev.minuto,
            eventos: alreadyExists ? prevEvents : [...prevEvents, ev],
          });
        });
      } else if (msg.type === 'probability_update') {
        const probUpdate = msg as WSProbabilityUpdate;
        if (probUpdate.match_id != null && probUpdate.match_id !== idPartido) return;
        setMatch((prev) => {
          if (!prev) return prev;
          return mergeMatchDetailPartial(prev, {
            probabilities: {
              prob_local: probUpdate.probabilities.prob_local,
              prob_empate: probUpdate.probabilities.prob_empate,
              prob_visitante: probUpdate.probabilities.prob_visitante,
            },
          });
        });
      }
    };

    connectMatch(idPartido, handleWSMessage);
    return () => disconnectMatch();
  }, [idPartido, connectMatch, disconnectMatch]);

  const fetchMatch = async () => {
    try {
      setError(null);
      setLoading(true);
      const data = await api.getMatch(idPartido);
      setMatch(data);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Error al cargar el partido');
    } finally {
      setLoading(false);
    }
  };

  const handleRefresh = async () => {
    await fetchMatch();
  };

  if (loading) {
    return (
      <Suspense fallback={<MatchDetailFallback />}>
        <MatchDetailSkeleton />
      </Suspense>
    );
  }

  if (error || !match) {
    return (
      <div className="space-y-6">
        <div>
          <h1 className="text-2xl font-bold text-white">Partido no encontrado</h1>
        </div>
        <Card className="glass text-center py-12">
          <CardContent>
            <p className="text-slate-400">{error || 'El partido no existe'}</p>
            <Button variant="outline" className="mt-4" onClick={() => window.history.back()}>
              <ChevronLeft className="w-4 h-4 mr-2" />
              Volver
            </Button>
          </CardContent>
        </Card>
      </div>
    );
  }

  return (
    <div className="space-y-6">
      <MatchHeroHeader match={match} onRefresh={handleRefresh} />

      <div className="grid gap-4 md:grid-cols-4">
        <div className="md:col-span-4">
          <MatchProbabilitiesCard match={match} />
        </div>
      </div>

      <TabsProvider value={activeTab} onValueChange={setActiveTab}>
        <TabsList className="w-full">
          <TabTrigger value="events" className="flex-1">
            <Flag className="w-4 h-4 mr-2" />
            Eventos
          </TabTrigger>
          <TabTrigger value="stats" className="flex-1">
            <BarChart3 className="w-4 h-4 mr-2" />
            Estadísticas
          </TabTrigger>
          <TabTrigger value="lineups" className="flex-1">
            <Users className="w-4 h-4 mr-2" />
            Alineaciones
          </TabTrigger>
          <TabTrigger value="contexto" className="flex-1">
            <ShieldCheckTab />
            Contexto y H2H
          </TabTrigger>
        </TabsList>

        <TabContent value="events" className="mt-4">
          <MatchTimelineTab match={match} />
        </TabContent>
        <TabContent value="stats" className="mt-4">
          <MatchStatsTab estadisticas={match.estadisticas ?? []} equipos={match.juega ?? []} />
        </TabContent>
        <TabContent value="lineups" className="mt-4">
          <MatchLineupsTab match={match} />
        </TabContent>
        <TabContent value="contexto" className="mt-4">
          <MatchContextTab match={match} />
        </TabContent>
      </TabsProvider>
    </div>
  );
}

function MatchDetailSkeleton() {
  return (
    <div className="space-y-6">
      <div className="flex items-center justify-between">
        <Skeleton className="h-8 w-48" />
        <Skeleton className="h-4 w-64 mt-2" />
      </div>
      <Card className="bg-stadium">
        <CardContent className="pt-6">
          <div className="flex items-center justify-between mb-6">
            <div className="flex items-center gap-4">
              <Skeleton variant="circular" className="w-12 h-12" />
              <div className="space-y-2">
                <Skeleton className="h-6 w-48" />
                <Skeleton className="h-4 w-32" />
              </div>
            </div>
            <Skeleton variant="circular" className="w-12 h-12" />
          </div>
        </CardContent>
      </Card>
      <Skeleton className="h-96 w-full" />
    </div>
  );
}

function MatchDetailFallback() {
  return <MatchDetailSkeleton />;
}

function ShieldCheckTab() {
  return <ShieldCheck className="w-4 h-4" />;
}

export default function MatchDetailPage() {
  return (
    <Suspense fallback={<MatchDetailFallback />}>
      <MatchDetailContent />
    </Suspense>
  );
}
