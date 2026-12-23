'use client';

import { useState, useEffect, useCallback, useRef } from 'react';
import { api } from '@/lib/api';
import { useWS } from '@/lib/ws-context';
import type { MatchBasicResponse, WSMessage, WSLiveSnapshot, WSMatchUpdate, WSMatchEvent, WSProbabilityUpdate, WSLiveSummary } from '@/lib/types';
import { Card, CardContent } from '@/components/ui/card';
import { Badge } from '@/components/ui/badge';
import { Skeleton } from '@/components/ui/skeleton';
import { CompetitionLogo } from '@/components/ui/competition-logo';
import { MatchCard } from '@/components/matches/MatchCard';
import { DateCalendarBar } from '@/components/matches/DateCalendarBar';
import { cn, getTeamsFromJuega } from '@/lib/utils';
import {
  RotateCcw,
  RefreshCw,
  ChevronDown,
  ChevronUp,
} from 'lucide-react';

const STATUS_ORDER: Record<string, number> = { en_juego: 0, medio_tiempo: 1, programado: 2, finalizado: 3, postergado: 4, cancelado: 5 };

// Relevancia de competiciones para ordenar los acordeones (el resto, alfabético).
const COMPETITION_PRIORITY: string[] = [
  'Liga Profesional',
  'Copa Argentina',
  'Champions League',
  'Libertadores',
  'Premier League',
  'LaLiga',
  'Serie A',
  'Bundesliga',
  'Ligue 1',
  'Brasileirão',
  'Sudamericana',
  'Europa League',
];

const normalizeName = (value: string) =>
  value
    .normalize('NFD')
    .replace(/[\u0300-\u036f]/g, '')
    .toLowerCase()
    .trim();

const isLiveStatus = (estado: MatchBasicResponse['estado']) =>
  estado === 'en_juego' || estado === 'medio_tiempo';

// Helpers de fecha para la barra de calendario (zona horaria local del navegador)
const parseLocalDate = (isoDate: string) => new Date(`${isoDate}T00:00:00`);
const pad = (n: number) => String(n).padStart(2, '0');

const diaDeSemana = (isoDate: string) => {
  const dias = ['Dom', 'Lun', 'Mar', 'Mié', 'Jue', 'Vie', 'Sáb'];
  return dias[parseLocalDate(isoDate).getDay()];
};

const diaDelMes = (isoDate: string) => pad(parseLocalDate(isoDate).getDate());
const mesCorto = (isoDate: string) => {
  const meses = ['Ene', 'Feb', 'Mar', 'Abr', 'May', 'Jun', 'Jul', 'Ago', 'Sep', 'Oct', 'Nov', 'Dic'];
  return meses[parseLocalDate(isoDate).getMonth()];
};

const getCompetitionId = (match: MatchBasicResponse): number | null => {
  const id = match.competicion?.id_competicion ?? match.id_competicion;
  return typeof id === 'number' && Number.isFinite(id) ? id : null;
};

interface LeagueGroup {
  id: number;
  nombre: string;
  pais: string | null;
  logo_url: string | null;
  hasLive: boolean;
  matches: MatchBasicResponse[];
}

const getCompetitionRank = (nombre: string): number => {
  const normalized = normalizeName(nombre);
  const index = COMPETITION_PRIORITY.findIndex((priority) =>
    normalized.includes(normalizeName(priority))
  );
  return index === -1 ? COMPETITION_PRIORITY.length : index;
};

const buildLeagueGroups = (list: MatchBasicResponse[]): LeagueGroup[] => {
  const groups = new Map<number, LeagueGroup>();

  for (const match of list) {
    // Fallback estable (-1) si un payload parcial no trae identidad de competición.
    const id = getCompetitionId(match) ?? -1;
    const existing = groups.get(id);
    const competition = match.competicion;

    if (existing) {
      existing.matches.push(match);
      existing.hasLive = existing.hasLive || isLiveStatus(match.estado);
      if (!existing.logo_url && competition?.logo_url) existing.logo_url = competition.logo_url;
      if (!existing.pais && competition?.pais) existing.pais = competition.pais;
      continue;
    }

    groups.set(id, {
      id,
      nombre: competition?.nombre || 'Otras competiciones',
      pais: competition?.pais ?? null,
      logo_url: competition?.logo_url ?? null,
      hasLive: isLiveStatus(match.estado),
      matches: [match],
    });
  }

  return Array.from(groups.values())
    .map((group) => ({ ...group, matches: sortMatches(group.matches) }))
    .sort((a, b) => {
      if (a.hasLive !== b.hasLive) return a.hasLive ? -1 : 1;
      const rankDiff = getCompetitionRank(a.nombre) - getCompetitionRank(b.nombre);
      if (rankDiff !== 0) return rankDiff;
      return a.nombre.localeCompare(b.nombre, 'es', { sensitivity: 'base' });
    });
};

const sortMatches = (list: MatchBasicResponse[]) =>
  [...list].sort((a, b) => {
    const statusDiff = (STATUS_ORDER[a.estado] ?? 99) - (STATUS_ORDER[b.estado] ?? 99);
    if (statusDiff !== 0) return statusDiff;
    const aTime = a.hora_inicio ? new Date(a.hora_inicio).getTime() : 0;
    const bTime = b.hora_inicio ? new Date(b.hora_inicio).getTime() : 0;
    return aTime - bTime;
  });

const isDemoMatch = (match: MatchBasicResponse): boolean => {
  if (match.espn_id?.startsWith('sim_')) return true;
  const { local, visitante } = getTeamsFromJuega(match.juega);
  const names = [local?.nombre, visitante?.nombre].filter(Boolean) as string[];
  return names.some(name => name === 'Local FC' || name === 'Visitante United');
};

// Merge parcial de un match proveniente de WS preservando juega/competicion/probabilities si no vienen en el payload.
function mergeMatchPartial(prev: MatchBasicResponse, incoming: Partial<MatchBasicResponse>): MatchBasicResponse {
  const definedIncoming = Object.fromEntries(
    Object.entries(incoming).filter(([, value]) => value !== undefined)
  ) as Partial<MatchBasicResponse>;

  const incomingJuega =
    Array.isArray(definedIncoming.juega) && definedIncoming.juega.length > 0
      ? definedIncoming.juega
      : undefined;

  return {
    ...prev,
    ...definedIncoming,
    juega: incomingJuega ?? prev.juega ?? [],
    competicion: definedIncoming.competicion ?? prev.competicion,
    id_competicion: definedIncoming.id_competicion ?? prev.id_competicion,
    probabilities:
      definedIncoming.probabilities !== undefined
        ? definedIncoming.probabilities
        : prev.probabilities,
  };
}

const getArgentinaISODate = (iso: string): string | null => {
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) return null;
  try {
    const parts = new Intl.DateTimeFormat('en-CA', {
      timeZone: 'America/Argentina/Buenos_Aires',
      year: 'numeric',
      month: '2-digit',
      day: '2-digit',
    }).formatToParts(date);
    const byType: Record<string, string> = {};
    for (const part of parts) {
      if (part.type !== 'literal') byType[part.type] = part.value;
    }
    return `${byType.year}-${byType.month}-${byType.day}`;
  } catch {
    return null;
  }
};

function isCompleteMatchForList(match: Partial<MatchBasicResponse>): match is MatchBasicResponse {
  return (
    typeof match.id_partido === 'number' &&
    typeof match.id_competicion === 'number' &&
    typeof match.espn_id === 'string' &&
    typeof match.hora_inicio === 'string' &&
    typeof match.estado === 'string' &&
    Array.isArray(match.juega)
  );
}

// Merge incremental de colecciones live (snapshot/summary): actualiza partidos
// ya presentes en la lista de la fecha activa preservando metadata estática, y
// opcionalmente inserta partidos nuevos de la fecha seleccionada (p. ej. un
// partido demo recién iniciado desde /admin).
function mergeLiveMatches(
  prev: MatchBasicResponse[],
  incoming: Partial<MatchBasicResponse>[],
  options?: { insertUnknown?: boolean; selectedDate?: string }
): MatchBasicResponse[] {
  const byId = new Map<number, Partial<MatchBasicResponse>>();
  for (const match of incoming) {
    if (typeof match.id_partido === 'number') {
      byId.set(match.id_partido, match);
    }
  }
  if (byId.size === 0) return prev;

  let changed = false;
  const seenIds = new Set<number>();
  const merged = prev.map((match) => {
    seenIds.add(match.id_partido);
    const update = byId.get(match.id_partido);
    if (!update) return match;
    changed = true;
    return mergeMatchPartial(match, update);
  });

  if (options?.insertUnknown) {
    for (const [id, candidate] of byId) {
      if (seenIds.has(id)) continue;
      if (!isCompleteMatchForList(candidate)) continue;
      if (options.selectedDate) {
        const matchDate = getArgentinaISODate(candidate.hora_inicio);
        if (!matchDate || matchDate !== options.selectedDate) continue;
      }
      merged.push(candidate);
      seenIds.add(id);
      changed = true;
    }
  }

  return changed ? sortMatches(merged) : prev;
}

export default function HomePage() {
  const [matches, setMatches] = useState<MatchBasicResponse[]>([]);
  const [loading, setLoading] = useState(true);
  const [syncing, setSyncing] = useState(false);
  // Fecha seleccionada: por defecto hoy en zona horaria local (se inicializa en useEffect para evitar new Date() en prerender)
  const [todayISO, setTodayISO] = useState<string>('');
  const [selectedDate, setSelectedDate] = useState<string>('');
  // Ref (no estado) para evitar re-renders y asegurar que syncToday se ejecute una sola vez por día visitado.
  const syncedDatesRef = useRef<Set<string>>(new Set());
  const initializedRef = useRef(false);
  // Ref sincronizada con la fecha activa + contador para descartar respuestas
  // viejas cuando el usuario cambia de fecha rápidamente.
  const selectedDateRef = useRef(selectedDate);
  const fetchSeqRef = useRef(0);

  // Mantener la ref sincronizada antes de que cualquier fetch async resuelva.
  useEffect(() => {
    selectedDateRef.current = selectedDate;
  }, [selectedDate]);

  // Fechas rápidas derivadas de hoy (solo disponibles tras la inicialización en el cliente).
  // Por defecto todas las ligas arrancan desplegadas (ausencia de clave = abierta).
  const [expandedLeagues, setExpandedLeagues] = useState<Record<number, boolean>>({});
  const { liveConnected, lastLiveMessage, liveMessageSeq } = useWS();
  // Ignora payloads anteriores al montaje: fetchMatches ya carga el estado actual.
  const lastProcessedSeqRef = useRef(liveMessageSeq);

  const fetchMatches = useCallback(async () => {
    // Evitar fetch con fecha vacía antes de que el useEffect de inicialización seteé hoy.
    if (!selectedDate) return;
    const requestId = ++fetchSeqRef.current;
    const fechaSolicitada = selectedDate;
    const isStale = () =>
      requestId !== fetchSeqRef.current || fechaSolicitada !== selectedDateRef.current;
    try {
      const data = await api.getMatches({ fecha: fechaSolicitada, limit: 150 });
      if (isStale()) return;
      let partidos = data.partidos;
      const tieneReales = partidos.some(m => !isDemoMatch(m));
      // Si no hay partidos reales y aún no se sincronizó este día, disparar sync bajo demanda una sola vez.
      if (!tieneReales && !syncedDatesRef.current.has(fechaSolicitada)) {
        try {
          await api.syncToday(fechaSolicitada);
          syncedDatesRef.current.add(fechaSolicitada);
          const data2 = await api.getMatches({ fecha: fechaSolicitada, limit: 150 });
          if (isStale()) return;
          partidos = data2.partidos;
        } catch (err) {
          console.error(`Sync automático falló para ${fechaSolicitada}:`, err);
        }
      }
      if (isStale()) return;
      setMatches(partidos.sort((a, b) => {
        const statusDiff = STATUS_ORDER[a.estado] - STATUS_ORDER[b.estado];
        if (statusDiff !== 0) return statusDiff;
        return new Date(a.hora_inicio).getTime() - new Date(b.hora_inicio).getTime();
      }));
    } catch (err) {
      if (isStale()) return;
      console.error(err instanceof Error ? err.message : 'Error al cargar partidos');
    } finally {
      if (!isStale()) setLoading(false);
    }
  }, [selectedDate]);

  const syncTodayForDate = useCallback(async (fecha: string) => {
    const requestId = ++fetchSeqRef.current;
    setSyncing(true);
    try {
      await api.syncToday(fecha);
      syncedDatesRef.current.add(fecha);
      const data = await api.getMatches({ fecha, limit: 150 });
      if (requestId !== fetchSeqRef.current || fecha !== selectedDateRef.current) return;
      setMatches(data.partidos.sort((a, b) => {
        const statusDiff = STATUS_ORDER[a.estado] - STATUS_ORDER[b.estado];
        if (statusDiff !== 0) return statusDiff;
        return new Date(a.hora_inicio).getTime() - new Date(b.hora_inicio).getTime();
      }));
    } catch (err) {
      console.error(`Sync falló para ${fecha}:`, err);
    } finally {
      setSyncing(false);
    }
  }, []);

  const handleDateChange = useCallback((isoDate: string) => {
    if (!isoDate) return;
    setSelectedDate(isoDate);
    syncedDatesRef.current.clear();
  }, []);

  useEffect(() => {
    // Inicializar fecha hoy una sola vez en el cliente (evita new Date() en prerender de Next.js)
    if (!initializedRef.current) {
      const todayAr = getArgentinaISODate(new Date().toISOString()) ?? new Date().toISOString().slice(0, 10);
      setTodayISO(todayAr);
      setSelectedDate(todayAr);
      initializedRef.current = true;
    }
    fetchMatches();
  }, [fetchMatches]);

  useEffect(() => {
    const handleSyncCompleted = () => {
      fetchMatches();
    };
    const handleSyncRequested = () => {
      syncTodayForDate(selectedDate);
    };
    window.addEventListener('cacique:sync-completed', handleSyncCompleted);
    window.addEventListener('cacique:sync-requested', handleSyncRequested);
    return () => {
      window.removeEventListener('cacique:sync-completed', handleSyncCompleted);
      window.removeEventListener('cacique:sync-requested', handleSyncRequested);
    };
  }, [fetchMatches, syncTodayForDate, selectedDate]);

  const handleWSMessage = useCallback((msg: WSMessage) => {
      if (msg.type === 'live_snapshot') {
        const liveSnapshot = msg as WSLiveSnapshot;
        setMatches(prev =>
          mergeLiveMatches(prev, liveSnapshot.matches as Partial<MatchBasicResponse>[], {
            insertUnknown: true,
            selectedDate: selectedDateRef.current,
          })
        );
      } else if (msg.type === 'match_update') {
        const update = msg as WSMatchUpdate;
        setMatches(prev => {
          // Un match_update trae sólo campos dinámicos: si el partido no está
          // en la lista de la fecha activa se ignora (no se inserta).
          if (!prev.some(m => m.id_partido === update.match.id_partido)) return prev;
          return prev.map(m =>
            m.id_partido === update.match.id_partido
              ? mergeMatchPartial(m, update.match as Partial<MatchBasicResponse>)
              : m
          );
        });
      } else if (msg.type === 'match_event') {
        const eventMsg = msg as WSMatchEvent;
        const matchId = eventMsg.match_id;
        if (matchId != null) {
          const ev = eventMsg.event;
          setMatches(prev =>
            prev.map(m => {
              if (m.id_partido !== matchId) return m;
              const patch: Partial<MatchBasicResponse> = {
                minuto_juego: ev.minuto ?? m.minuto_juego,
              };
              if (ev.tipo === 'gol') {
                if (ev.origen === 'local') {
                  patch.resultado_local = (m.resultado_local ?? 0) + 1;
                } else if (ev.origen === 'visitante') {
                  patch.resultado_visitante = (m.resultado_visitante ?? 0) + 1;
                }
              }
              return mergeMatchPartial(m, patch);
            })
          );
        }
      } else if (msg.type === 'probability_update') {
        const probUpdate = msg as WSProbabilityUpdate;
        setMatches(prev => {
          let targetId = probUpdate.match_id ?? null;
          if (targetId == null) {
            const liveOnes = prev.filter(m => m.estado === 'en_juego' || m.estado === 'medio_tiempo');
            if (liveOnes.length === 1) targetId = liveOnes[0].id_partido;
          }
          if (targetId == null) return prev;
          if (!prev.some(m => m.id_partido === targetId)) return prev;
          return prev.map(m =>
            m.id_partido === targetId
              ? mergeMatchPartial(m, { probabilities: probUpdate.probabilities })
              : m
          );
        });
      } else if (msg.type === 'live_summary') {
        const summary = msg as WSLiveSummary;
        setMatches(prev =>
          mergeLiveMatches(prev, summary.matches as Partial<MatchBasicResponse>[], {
            insertUnknown: true,
            selectedDate: selectedDateRef.current,
          })
        );
      }
  }, []);

  useEffect(() => {
    if (!lastLiveMessage || liveMessageSeq <= lastProcessedSeqRef.current) return;
    lastProcessedSeqRef.current = liveMessageSeq;
    handleWSMessage(lastLiveMessage);
  }, [lastLiveMessage, liveMessageSeq, handleWSMessage]);

  // Los partidos demo del simulador nunca se muestran en el dashboard público.
  const visibleMatches = matches.filter(m => !isDemoMatch(m));

  const leagueGroups = buildLeagueGroups(visibleMatches);
  const allLeaguesExpanded =
    leagueGroups.length > 0 && leagueGroups.every(league => expandedLeagues[league.id] ?? true);

  const toggleLeague = (leagueId: number) => {
    setExpandedLeagues(prev => ({
      ...prev,
      [leagueId]: !(prev[leagueId] ?? true),
    }));
  };

  const toggleAllLeagues = () => {
    setExpandedLeagues(
      Object.fromEntries(leagueGroups.map(league => [league.id, !allLeaguesExpanded]))
    );
  };

  if (loading) {
    return (
      <div className="mx-auto w-full max-w-5xl space-y-6">
        <div className="flex items-center justify-between gap-4">
          <div>
            <h1 className="text-2xl font-semibold tracking-tight text-white">En Vivo & Partidos</h1>
            <p className="mt-1 text-sm text-slate-400">Resultados y seguimiento en tiempo real</p>
          </div>
          <span className="inline-flex h-9 w-9 items-center justify-center rounded-lg border border-white/10 bg-white/[0.04] text-slate-300">
            <RotateCcw className="h-4 w-4 animate-spin" />
          </span>
        </div>
        <div className="grid gap-4 md:grid-cols-2 lg:grid-cols-3">
          {[...Array(6)].map((_, i) => (
            <Card key={`skeleton-match-${i}`} className="bg-stadium">
              <CardContent className="pt-6">
                <div className="flex items-center justify-between mb-4">
                  <Skeleton className="h-5 w-32" />
                  <Skeleton className="h-6 w-24" />
                </div>
                <div className="flex items-center justify-between">
                  <div className="flex items-center gap-4">
                    <Skeleton variant="circular" className="w-12 h-12" />
                    <div className="space-y-2">
                      <Skeleton className="h-4 w-24" />
                      <Skeleton className="h-3 w-16" />
                    </div>
                  </div>
                  <Skeleton variant="circular" className="w-12 h-12" />
                </div>
              </CardContent>
            </Card>
          ))}
        </div>
      </div>
    );
  }

  return (
    <div className="mx-auto w-full max-w-5xl space-y-6">
      {/* Header */}
      <div className="flex flex-col gap-4 sm:flex-row sm:items-center sm:justify-between">
        <div className="min-w-0">
          <h1 className="text-2xl font-semibold tracking-tight text-white">En Vivo & Partidos</h1>
          <p className="mt-1 flex flex-wrap items-center gap-x-2 gap-y-1 text-sm text-slate-400">
            <span>Resultados y seguimiento en tiempo real</span>
            {liveConnected && (
              <span
                className="inline-flex items-center gap-1.5"
                title="Conexión WebSocket activa — actualizaciones en tiempo real"
              >
                <span className="h-1.5 w-1.5 rounded-full bg-emerald-400" aria-hidden="true" />
                <span>Actualización en vivo</span>
              </span>
            )}
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2 sm:justify-end">
          <button
            type="button"
            onClick={toggleAllLeagues}
            disabled={leagueGroups.length === 0}
            className="inline-flex h-9 items-center justify-center gap-1.5 whitespace-nowrap rounded-lg border border-white/10 bg-white/[0.04] px-3 text-xs font-medium text-slate-200 transition-colors hover:bg-white/[0.08] focus-visible:outline-none focus-visible:ring-1 focus-visible:ring-emerald-500/50 disabled:pointer-events-none disabled:opacity-40"
          >
            {allLeaguesExpanded ? (
              <ChevronUp className="h-4 w-4" />
            ) : (
              <ChevronDown className="h-4 w-4" />
            )}
            {allLeaguesExpanded ? 'Contraer todas' : 'Expandir todas'}
          </button>
          <button
            type="button"
            onClick={fetchMatches}
            disabled={syncing}
            className="inline-flex h-9 items-center justify-center gap-2 whitespace-nowrap rounded-lg border border-white/10 bg-white/[0.04] px-3 text-xs font-medium text-slate-200 transition-colors hover:bg-white/[0.08] focus-visible:outline-none focus-visible:ring-1 focus-visible:ring-emerald-500/50 disabled:pointer-events-none disabled:opacity-40"
          >
            <RotateCcw className={cn('h-4 w-4', syncing && 'animate-spin')} />
            Actualizar
          </button>
        </div>
      </div>

      {/* Barra de fecha y calendario */}
      {selectedDate && (
        <DateCalendarBar
          selectedDate={selectedDate}
          todayISO={todayISO}
          onDateChange={handleDateChange}
        />
      )}

      {/* Aviso compacto sólo si el WebSocket no está conectado */}
      {!liveConnected && (
        <div
          role="status"
          className="flex items-center justify-between gap-3 rounded-xl border border-amber-500/20 bg-amber-500/[0.06] px-3 py-2 text-xs text-amber-200/90"
        >
          <div className="flex min-w-0 items-center gap-2">
            <span className="h-1.5 w-1.5 shrink-0 rounded-full bg-amber-400" aria-hidden="true" />
            <span className="truncate">Sin conexión en vivo. Reintentando actualizaciones...</span>
          </div>
          <button
            type="button"
            onClick={() => window.location.reload()}
            className="inline-flex shrink-0 items-center gap-1.5 rounded-md px-2 py-1 font-medium text-amber-200 transition-colors hover:bg-amber-500/10 hover:text-amber-100"
          >
            <RefreshCw className="h-3.5 w-3.5" />
            Reintentar
          </button>
        </div>
      )}

      {/* Partidos agrupados por liga (acordeones) */}
      {leagueGroups.length > 0 && (
        <div className="space-y-4">
          {leagueGroups.map(league => {
            const isExpanded = expandedLeagues[league.id] ?? true;
            const liveCount = league.matches.filter(m => isLiveStatus(m.estado)).length;

            return (
              <section
                key={`league-${league.id}`}
                className={cn(
                  'rounded-xl border bg-slate-900/40 overflow-hidden transition-colors',
                  league.hasLive ? 'border-emerald-500/30' : 'border-slate-800/60'
                )}
              >
                <button
                  type="button"
                  onClick={() => toggleLeague(league.id)}
                  aria-expanded={isExpanded}
                  className="w-full flex items-center gap-3 p-3 sm:p-4 text-left hover:bg-slate-800/40 transition-colors"
                >
                  <CompetitionLogo src={league.logo_url} name={league.nombre} size="sm" />

                  <div className="flex flex-wrap items-center gap-2 min-w-0 flex-1">
                    <span className="font-semibold text-white truncate">{league.nombre}</span>
                    {league.pais && (
                      <Badge variant="outline" size="sm" className="whitespace-nowrap">
                        {league.pais}
                      </Badge>
                    )}
                    {league.hasLive && (
                      <span className="inline-flex items-center gap-1.5 rounded-full bg-emerald-500/15 px-2 py-0.5 text-[11px] font-semibold text-emerald-400 whitespace-nowrap">
                        <span className="relative flex h-1.5 w-1.5 rounded-full bg-emerald-400">
                          <span className="absolute inset-0 rounded-full bg-emerald-400 animate-ping opacity-75" />
                        </span>
                        {liveCount} EN VIVO
                      </span>
                    )}
                  </div>

                  <span className="text-xs text-slate-500 whitespace-nowrap hidden sm:inline">
                    {league.matches.length} {league.matches.length === 1 ? 'partido' : 'partidos'}
                  </span>
                  <ChevronDown
                    className={cn(
                      'w-5 h-5 text-slate-400 flex-shrink-0 transition-transform duration-200',
                      isExpanded && 'rotate-180'
                    )}
                  />
                </button>

                {isExpanded && (
                  <div className="p-3 sm:p-4 pt-0">
                    <div className="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-3 gap-4">
                      {league.matches.map((match) => (
                        <MatchCard
                          key={match.id_partido}
                          match={match}
                          isLive={isLiveStatus(match.estado)}
                        />
                      ))}
                    </div>
                  </div>
                )}
              </section>
            );
          })}
        </div>
      )}

      {visibleMatches.length === 0 && !loading && (
        <Card className="glass text-center py-12">
          <CardContent>
            <p className="text-slate-400">
              No hay partidos programados para {diaDeSemana(selectedDate)} {diaDelMes(selectedDate)} de {mesCorto(selectedDate)}.
            </p>
          </CardContent>
        </Card>
      )}
    </div>
  );
}
