'use client';

import { Suspense, useCallback, useEffect, useMemo, useRef, useState, Fragment } from 'react';
import { useSearchParams } from 'next/navigation';
import { api } from '@/lib/api';
import type {
  CompetitionResponse,
  MatchBasicResponse,
  StandingListResponse,
  StandingResponse,
  SyncResponse,
} from '@/lib/types';
import Link from 'next/link';
import {
  Card,
  CardHeader,
  CardTitle,
  CardContent,
} from '@/components/ui/card';
import { Badge } from '@/components/ui/badge';
import { Skeleton } from '@/components/ui/skeleton';
import { Avatar } from '@/components/ui/avatar';
import { CompetitionLogo } from '@/components/ui/competition-logo';
import { TabsProvider, TabsList, TabTrigger, TabContent } from '@/components/ui/tabs';
import { Button } from '@/components/ui/button';
import { cn, getMatchStatusLabel } from '@/lib/utils';
import {
  Trophy,
  RefreshCw,
  Loader2,
  Football,
  Hash,
  ChevronLeft,
  ChevronRight,
  ChevronDown,
} from 'lucide-react';

const COMPETITION_TYPE_LABEL: Record<string, { label: string; badge: string }> = {
  liga: { label: 'Liga', badge: 'bg-blue-500/20 text-blue-400 border border-blue-500/30' },
  copa: { label: 'Copa', badge: 'bg-amber-500/20 text-amber-400 border border-amber-500/30' },
};

export default function CompetitionsPage() {
  return (
    <Suspense fallback={<div className="min-h-[400px] flex items-center justify-center">Cargando torneos...</div>}>
      <CompetitionsPageContent />
    </Suspense>
  );
}

function CompetitionsPageContent() {
  const searchParams = useSearchParams();
  const queryId = searchParams.get('id');
  const initialSelectedId = queryId ? parseInt(queryId, 10) : null;

  const [competitions, setCompetitions] = useState<CompetitionResponse[]>([]);
  const [selectedCompetitionId, setSelectedCompetitionId] = useState<number | null>(
    initialSelectedId
  );
  const [standings, setStandings] = useState<StandingListResponse | null>(null);
  const [matches, setMatches] = useState<MatchBasicResponse[]>([]);
  const [loading, setLoading] = useState(true);
  const [standingsLoading, setStandingsLoading] = useState(false);
  const [matchesLoading, setMatchesLoading] = useState(false);
  const [syncLoading, setSyncLoading] = useState(false);
  const [syncResult, setSyncResult] = useState<SyncResponse | null>(null);
  const [selectedJornadaFilter, setSelectedJornadaFilter] = useState<string>('Todas');
  const [isJornadaMenuOpen, setIsJornadaMenuOpen] = useState(false);
  const jornadaMenuTriggerRef = useRef<HTMLButtonElement>(null);
  const jornadaMenuContainerRef = useRef<HTMLDivElement>(null);
  const selectedJornadaOptionRef = useRef<HTMLButtonElement>(null);

  // Cerrar el menú desplegable al hacer clic afuera o presionar Escape,
  // y hacer scroll automático a la jornada seleccionada al abrirlo.
  useEffect(() => {
    const handleClickOutside = (event: MouseEvent) => {
      if (
        isJornadaMenuOpen &&
        jornadaMenuContainerRef.current &&
        !jornadaMenuContainerRef.current.contains(event.target as Node)
      ) {
        setIsJornadaMenuOpen(false);
      }
    };
    const handleKeyDown = (event: KeyboardEvent) => {
      if (event.key === 'Escape') setIsJornadaMenuOpen(false);
    };
    document.addEventListener('mousedown', handleClickOutside);
    document.addEventListener('keydown', handleKeyDown);
    // Scroll automático hacia la jornada seleccionada actualmente al abrir el menú.
    if (isJornadaMenuOpen && selectedJornadaOptionRef.current) {
      selectedJornadaOptionRef.current.scrollIntoView({ block: 'nearest' });
    }
    return () => {
      document.removeEventListener('mousedown', handleClickOutside);
      document.removeEventListener('keydown', handleKeyDown);
    };
  }, [isJornadaMenuOpen]);

  // Fetch competitions list
  const fetchCompetitions = useCallback(async () => {
    try {
      const data = await api.getCompetitions();
      setCompetitions(data.competiciones);

      // Si no hay selección inicial y hay competiciones, seleccionar la primera
      if (data.competiciones.length > 0 && !selectedCompetitionId) {
        const firstId = data.competiciones[0].id_competicion;
        setSelectedCompetitionId(firstId);
        // Sincronizar con URL sin recargar
        if (typeof window !== 'undefined' && window.history.replaceState) {
          window.history.replaceState(null, '', `?id=${firstId}`);
        }
      }
    } catch (err) {
      console.error('Failed to fetch competitions:', err);
    } finally {
      setLoading(false);
    }
  }, [selectedCompetitionId]);

  // Fetch standings of the selected competition
  const fetchStandings = useCallback(async (id: number) => {
    setStandingsLoading(true);
    try {
      const data = await api.getCompetitionStandings(id);
      setStandings(data);
    } catch (err) {
      console.error('Failed to fetch standings:', err);
      setStandings(null);
    } finally {
      setStandingsLoading(false);
    }
  }, []);

  // Fetch matches of the selected competition
  const fetchMatches = useCallback(async (id: number) => {
    setMatchesLoading(true);
    try {
      const data = await api.getMatches({ id_competicion: id, limit: 500 });
      setMatches(data.partidos);
    } catch (err) {
      console.error('Failed to fetch matches:', err);
      setMatches([]);
    } finally {
      setMatchesLoading(false);
    }
  }, []);

  useEffect(() => {
    fetchCompetitions();
  }, [fetchCompetitions]);

  // When selection changes (via URL or click), load details
  useEffect(() => {
    if (selectedCompetitionId) {
      fetchStandings(selectedCompetitionId);
      fetchMatches(selectedCompetitionId);
    } else {
      setStandings(null);
      setMatches([]);
    }
  }, [selectedCompetitionId, fetchStandings, fetchMatches]);

  const selectedCompetition = competitions.find(
    (c) => c.id_competicion === selectedCompetitionId
  );

  const tipoInfo = selectedCompetition?.especializacion?.tipo
    ? COMPETITION_TYPE_LABEL[selectedCompetition.especializacion.tipo] ||
      COMPETITION_TYPE_LABEL.liga
    : COMPETITION_TYPE_LABEL.liga;

  // KPIs
  const equiposCount = standings?.posiciones.length ?? 0;
  const partidosCount = matches.length;
  const lider = standings?.posiciones[0];

  // Group standings by grupo/zona
  const standingsByGroup = useMemo(() => {
    const groups = new Map<string, StandingResponse[]>();
    for (const p of standings?.posiciones ?? []) {
      const key = p.grupo || 'General';
      if (!groups.has(key)) groups.set(key, []);
      groups.get(key)!.push(p);
    }
    return Array.from(groups.entries());
  }, [standings]);

  // Split matches by state
  const liveMatches = matches.filter((m) => m.estado === 'en_juego' || m.estado === 'medio_tiempo');
  const upcomingMatches = matches.filter(
    (m) => m.estado === 'programado' || m.estado === 'postergado'
  );
  const finishedMatches = matches.filter((m) => m.estado === 'finalizado');

  // Group matches by jornada for the Fixture tab
  const getJornadaKey = useCallback((m: MatchBasicResponse): string => {
    if (m.jornada) return m.jornada;
    // Fallback: agrupar por fecha local (es-AR) para coincidir con la fecha de cada fila (DD/MM/YYYY)
    try {
      return m.hora_inicio
        ? new Date(m.hora_inicio).toLocaleDateString('es-AR', {
            day: '2-digit',
            month: '2-digit',
            year: 'numeric',
          })
        : 'Sin fecha';
    } catch {
      return 'Sin fecha';
    }
  }, []);

  const matchesByJornada = useMemo(() => {
    const groups = new Map<string, MatchBasicResponse[]>();
    for (const m of matches) {
      const key = getJornadaKey(m);
      if (!groups.has(key)) groups.set(key, []);
      groups.get(key)!.push(m);
    }
    // Ordenar cada grupo por fecha_hora ASC
    for (const [, partidos] of groups) {
      partidos.sort((a, b) => new Date(a.hora_inicio).getTime() - new Date(b.hora_inicio).getTime());
    }
    return groups;
  }, [matches, getJornadaKey]);

  // Lista de jornadas ordenadas: Fecha 1, Fecha 2, ... numéricas primero, luego el resto alfabético
  const jornadasList = useMemo(() => {
    const fechaRegex = /^Fecha\s+(\d+)$/i;
    const fechas: Array<{ num: number; key: string }> = [];
    const otros: string[] = [];
    for (const key of matchesByJornada.keys()) {
      const m = key.match(fechaRegex);
      if (m) {
        fechas.push({ num: parseInt(m[1], 10), key });
      } else {
        otros.push(key);
      }
    }
    fechas.sort((a, b) => a.num - b.num);
    otros.sort();
    return [...fechas.map((f) => f.key), ...otros];
  }, [matchesByJornada]);

  // Jornada por defecto: la última con partidos jugados (finalizado), o la más cercana a hoy.
  const numericJornadas = jornadasList.filter((j) => /^Fecha\s+\d+$/i.test(j));
  const defaultJornada = useMemo(() => {
    if (numericJornadas.length === 0) return 'Todas';
    // 1) Última jornada con partidos finalizados
    const finalizados = matches.filter((m) => m.estado === 'finalizado');
    if (finalizados.length > 0) {
      const nums = finalizados
        .map((m) => getJornadaKey(m))
        .filter((j) => /^Fecha\s+\d+$/i.test(j))
        .map((j) => parseInt(j.replace(/^Fecha\s*/i, ''), 10))
        .filter((n) => !isNaN(n));
      if (nums.length > 0) {
        return `Fecha ${Math.max(...nums)}`;
      }
    }
    // 2) Jornada con partido más cercano a hoy
    const hoy = new Date();
    hoy.setHours(0, 0, 0, 0);
    let mejor = numericJornadas[0];
    let mejorDiff = Infinity;
    for (const j of numericJornadas) {
      for (const m of matches.filter((mm) => getJornadaKey(mm) === j)) {
        const diff = Math.abs(new Date(m.hora_inicio).getTime() - hoy.getTime());
        if (diff < mejorDiff) {
          mejorDiff = diff;
          mejor = j;
        }
      }
    }
    return mejor;
  }, [matches, numericJornadas, getJornadaKey]);

  // Inicializar / resetear el filtro al default al cargar los partidos de una competición.
  useEffect(() => {
    setSelectedJornadaFilter(defaultJornada);
  }, [defaultJornada]);

  const filteredMatches = useMemo(() => {
    if (selectedJornadaFilter === 'Todas') return matches;
    return matches.filter((m) => getJornadaKey(m) === selectedJornadaFilter);
  }, [matches, selectedJornadaFilter, getJornadaKey]);

  const jornadaIndex = numericJornadas.indexOf(selectedJornadaFilter);

  const handleSelectCompetition = (id: number) => {
    setSelectedCompetitionId(id);
    if (typeof window !== 'undefined' && window.history.pushState) {
      window.history.pushState(null, '', `?id=${id}`);
    }
  };

  // Navega a la jornada anterior/siguiente dentro de las jornadas numéricas ordenadas.
  const handleJornadaChange = useCallback(
    (dir: 'prev' | 'next') => {
      if (selectedJornadaFilter === 'Todas' || numericJornadas.length === 0) return;
      const idx = numericJornadas.indexOf(selectedJornadaFilter);
      if (idx === -1) return;
      let nextIdx = dir === 'prev' ? idx - 1 : idx + 1;
      if (nextIdx < 0) nextIdx = 0;
      if (nextIdx >= numericJornadas.length) nextIdx = numericJornadas.length - 1;
      setSelectedJornadaFilter(numericJornadas[nextIdx]);
    },
    [selectedJornadaFilter, numericJornadas]
  );

  const handleSync = async () => {
    if (!selectedCompetitionId) return;
    setSyncLoading(true);
    setSyncResult(null);
    try {
      const result = await api.syncCompetition(selectedCompetitionId);
      setSyncResult(result);
      // Recargar datos tras sincronizar
      await fetchStandings(selectedCompetitionId);
      await fetchMatches(selectedCompetitionId);
    } catch (err) {
      console.error('Failed to sync competition:', err);
    } finally {
      setSyncLoading(false);
    }
  };

  if (loading) {
    return (
      <div className="space-y-6">
        <div>
          <h1 className="text-2xl font-bold text-white">Competiciones</h1>
          <p className="text-slate-400 mt-1">Tablas de posiciones y torneos activos</p>
        </div>
        <div className="grid gap-4 md:grid-cols-2 lg:grid-cols-3">
          {[...Array(6)].map((_, i) => (
            <Card key={i} className="bg-stadium">
              <CardContent className="pt-6">
                <Skeleton className="h-8 w-48 mb-4" />
                <Skeleton className="h-4 w-64" />
              </CardContent>
            </Card>
          ))}
        </div>
      </div>
    );
  }

  return (
    <div className="space-y-6">
      {/* Header */}
      <div>
        <h1 className="text-2xl font-bold text-white">Competiciones</h1>
        <p className="text-slate-400 mt-1">
          Seleccioná un torneo para ver su tabla de posiciones, partidos y resumen.
        </p>
      </div>

      {/* Master-Detail layout: lista vertical izquierda + detalle derecha */}
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-6 items-start">
        {/* Columna izquierda: lista vertical de competiciones */}
        <div className="lg:col-span-4 xl:col-span-3">
          <Card className="overflow-hidden">
            <CardHeader>
              <CardTitle className="flex items-center gap-2">
                <Football className="w-5 h-5" />
                Todos los torneos
              </CardTitle>
            </CardHeader>
            <CardContent className="p-0">
              <div className="flex flex-col gap-2 p-3">
                {competitions.length === 0 ? (
                  <div className="p-12 text-center text-slate-400">
                    <Trophy className="w-10 h-10 mx-auto mb-3 text-slate-600" />
                    <p>No hay competiciones disponibles</p>
                  </div>
                ) : (
                  competitions.map((c) => {
                    const isSelected = c.id_competicion === selectedCompetitionId;
                    const compTipoInfo =
                      c.especializacion?.tipo === 'copa'
                        ? COMPETITION_TYPE_LABEL.copa
                        : COMPETITION_TYPE_LABEL.liga;
                    return (
                      <button
                        key={c.id_competicion}
                        onClick={() => handleSelectCompetition(c.id_competicion)}
                        className={cn(
                          'rounded-lg px-3 py-2.5 flex items-center gap-3 text-left transition-colors border-l-2 border-transparent',
                          isSelected
                            ? 'bg-white/[0.07] text-white border-l-2 border-emerald-400 font-semibold'
                            : 'text-slate-300 hover:bg-white/[0.04] hover:text-white'
                        )}
                      >
                        <div className="flex items-center gap-3 shrink-0">
                          <div className="flex items-center justify-center h-8 w-8 shrink-0 rounded-lg bg-white/95 p-1">
                            <CompetitionLogo
                              src={c.logo_url}
                              name={c.nombre}
                              size="md"
                              className="w-full h-full"
                            />
                          </div>
                          <div className="min-w-0 flex flex-col">
                            <span className="text-sm font-semibold text-white truncate">
                              {c.nombre}
                            </span>
                            <span className="text-xs text-slate-400 truncate">
                              {c.pais} · {compTipoInfo.label}
                            </span>
                          </div>
                        </div>
                      </button>
                    );
                  })
                )}
              </div>
            </CardContent>
          </Card>
        </div>

        {/* Columna derecha: detalle de la competición seleccionada */}
        <div className="lg:col-span-8 xl:col-span-9 space-y-6">
          {selectedCompetition && (
        <>
          {/* Cabecera del torneo */}
          <Card className="glass overflow-hidden">
            <CardContent className="p-0">
              <div className="p-6 sm:p-8">
                <div className="flex flex-col sm:flex-row sm:items-start sm:justify-between gap-6">
                  <div className="flex flex-col sm:flex-row sm:items-center gap-4">
                    <div className="flex items-center justify-center w-20 h-20 shrink-0">
                      <CompetitionLogo
                        src={selectedCompetition.logo_url}
                        name={selectedCompetition.nombre}
                        size="lg"
                        className="w-full h-full"
                      />
                    </div>
                    <div>
                      <h2 className="text-2xl font-bold text-white">{selectedCompetition.nombre}</h2>
                      <div className="flex items-center gap-3 mt-2 text-sm text-slate-400">
                        <span className="rounded bg-slate-800/90 px-2 py-0.5 text-xs text-slate-300">
                          {selectedCompetition.pais}
                        </span>
                        <span className="rounded bg-slate-800/90 px-2 py-0.5 text-xs text-slate-300">
                          {tipoInfo.label}
                        </span>
                        <span className="rounded bg-slate-800/90 px-2 py-0.5 text-xs text-slate-300">
                          Temporada {selectedCompetition.temporada}
                        </span>
                      </div>
                    </div>
                  </div>

                  <div className="flex flex-col sm:flex-row gap-3 w-full sm:w-auto justify-end">
                    <div className="flex items-center gap-2 text-sm text-slate-400">
                      <Hash className="w-4 h-4" />
                      <span>ID: {selectedCompetition.id_competicion}</span>
                    </div>
                    <Button
                      variant="outline"
                      size="sm"
                      onClick={handleSync}
                      disabled={syncLoading}
                      className="text-slate-300 border-slate-600 hover:bg-white/[0.05] hover:text-white"
                    >
                      {syncLoading ? (
                        <Loader2 className="w-4 h-4 animate-spin mr-2" />
                      ) : (
                        <RefreshCw className="w-4 h-4 mr-2" />
                      )}
                      Actualizar Torneo
                    </Button>
                  </div>
                </div>

                {/* KPIs rápidos */}
                <div className="mt-6 sm:mt-8 grid gap-4 sm:grid-cols-4 border-t border-slate-700/50 pt-6">
                  <div className="text-center">
                    <div className="text-xs text-slate-500 uppercase tracking-wider">Equipos</div>
                    <div className="text-2xl font-bold text-white">{equiposCount}</div>
                  </div>
                  <div className="text-center">
                    <div className="text-xs text-slate-500 uppercase tracking-wider">Partidos</div>
                    <div className="text-2xl font-bold text-white">{partidosCount}</div>
                  </div>
                  <div className="text-center">
                    <div className="text-xs text-slate-500 uppercase tracking-wider">Líder</div>
                    <div className="text-sm font-bold text-emerald-400 truncate">
                      {lider?.equipo_nombre || '—'}
                    </div>
                  </div>
                  <div className="text-center">
                    <div className="text-xs text-slate-500 uppercase tracking-wider">PTS</div>
                    <div className="text-2xl font-bold text-white">{lider?.puntos ?? '—'}</div>
                  </div>
                </div>

                {syncResult && (
                  <div className="mt-4 p-3 rounded-lg bg-emerald-500/10 border border-emerald-500/20 text-emerald-300 text-sm">
                    {syncResult.mensaje} — {syncResult.partidos_actualizados} partidos, {syncResult.competiciones_actualizadas} competiciones
                  </div>
                )}
              </div>
            </CardContent>
          </Card>

          {/* Pestañas de detalle */}
          <Card className="glass overflow-hidden">
            <TabsProvider defaultValue="standings">
              <TabsList className="p-1">
                <TabTrigger value="standings" className="px-4">
                  Tabla de Posiciones
                </TabTrigger>
                <TabTrigger value="matches" className="px-4">
                  Fixture
                </TabTrigger>
              </TabsList>

              {/* Tab 1: Tabla de Posiciones */}
              <TabContent value="standings" className="p-0">
                <CardContent className="p-0">
                  <div className="overflow-x-auto">
                    <table className="w-full caption-bottom">
                      <thead>
                        <tr className="bg-slate-900/50 border-b border-slate-800">
                          {standingsByGroup.length > 1 ? (
                            <>
                              <th className="px-6 py-3 text-left text-xs font-semibold text-slate-400 uppercase tracking-wider w-12">
                                Zona
                              </th>
                              <th className="px-6 py-3 text-left text-xs font-semibold text-slate-400 uppercase tracking-wider w-12">
                                POS
                              </th>
                              <th className="px-6 py-3 text-left text-xs font-semibold text-slate-400 uppercase tracking-wider">
                                Equipo
                              </th>
                              <th className="px-6 py-3 text-right text-xs font-semibold text-slate-400 uppercase tracking-wider w-12">
                                PTS
                              </th>
                              <th className="px-6 py-3 text-right text-xs font-semibold text-slate-400 uppercase tracking-wider w-12">
                                PJ
                              </th>
                              <th className="px-6 py-3 text-right text-xs font-semibold text-slate-400 uppercase tracking-wider w-12">
                                PG
                              </th>
                              <th className="px-6 py-3 text-right text-xs font-semibold text-slate-400 uppercase tracking-wider w-12">
                                PE
                              </th>
                              <th className="px-6 py-3 text-right text-xs font-semibold text-slate-400 uppercase tracking-wider w-12">
                                PP
                              </th>
                              <th className="px-6 py-3 text-right text-xs font-semibold text-slate-400 uppercase tracking-wider w-12">
                                GF
                              </th>
                              <th className="px-6 py-3 text-right text-xs font-semibold text-slate-400 uppercase tracking-wider w-12">
                                GC
                              </th>
                              <th className="px-6 py-3 text-right text-xs font-semibold text-slate-400 uppercase tracking-wider w-16">
                                Dif
                              </th>
                              <th className="px-6 py-3 text-left text-xs font-semibold text-slate-400 uppercase tracking-wider w-40">
                                Forma
                              </th>
                            </>
                          ) : (
                            <>
                              <th className="px-6 py-3 text-left text-xs font-semibold text-slate-400 uppercase tracking-wider w-12">
                                POS
                              </th>
                              <th className="px-6 py-3 text-left text-xs font-semibold text-slate-400 uppercase tracking-wider">
                                Equipo
                              </th>
                              <th className="px-6 py-3 text-right text-xs font-semibold text-slate-400 uppercase tracking-wider w-12">
                                PTS
                              </th>
                              <th className="px-6 py-3 text-right text-xs font-semibold text-slate-400 uppercase tracking-wider w-12">
                                PJ
                              </th>
                              <th className="px-6 py-3 text-right text-xs font-semibold text-slate-400 uppercase tracking-wider w-12">
                                PG
                              </th>
                              <th className="px-6 py-3 text-right text-xs font-semibold text-slate-400 uppercase tracking-wider w-12">
                                PE
                              </th>
                              <th className="px-6 py-3 text-right text-xs font-semibold text-slate-400 uppercase tracking-wider w-12">
                                PP
                              </th>
                              <th className="px-6 py-3 text-right text-xs font-semibold text-slate-400 uppercase tracking-wider w-12">
                                GF
                              </th>
                              <th className="px-6 py-3 text-right text-xs font-semibold text-slate-400 uppercase tracking-wider w-12">
                                GC
                              </th>
                              <th className="px-6 py-3 text-right text-xs font-semibold text-slate-400 uppercase tracking-wider w-16">
                                Dif
                              </th>
                              <th className="px-6 py-3 text-left text-xs font-semibold text-slate-400 uppercase tracking-wider w-40">
                                Forma
                              </th>
                            </>
                          )}
                        </tr>
                      </thead>
                      <tbody className="divide-y divide-slate-800/50">
                        {standingsByGroup.map(([grupo, equipos]) => (
                          <Fragment key={grupo}>
                            {standingsByGroup.length > 1 && (
                              <tr>
                                <td colSpan={12} className="px-6 py-2 bg-slate-800/50">
                                  <span className="text-xs font-semibold text-slate-400 uppercase tracking-wider">
                                    {grupo}
                                  </span>
                                </td>
                              </tr>
                            )}
                            {equipos.map((team, index) => (
                              <tr
                                key={`${team.id_equipo}-${index}`}
                                className={cn(
                                  'hover:bg-slate-800/50 transition-colors',
                                  team.posicion === 1 && 'bg-emerald-500/5',
                                  team.posicion === 2 && 'bg-emerald-500/3',
                                  team.posicion === 3 && 'bg-emerald-500/2'
                                )}
                              >
                                {standingsByGroup.length > 1 && (
                                  <td className="px-6 py-3 text-slate-400">{grupo}</td>
                                )}
                                <td className="px-6 py-3">
                                  <span className={cn(
                                    'font-bold tabular-nums',
                                    team.posicion === 1 && 'text-emerald-400 text-lg',
                                    team.posicion === 2 && 'text-amber-400',
                                    team.posicion === 3 && 'text-amber-300'
                                  )}>
                                    {team.posicion}
                                  </span>
                                </td>
                                <td className="px-6 py-3">
                                  <div className="flex items-center gap-3">
                                    <Avatar
                                      src={team.equipo_escudo}
                                      fallback={team.equipo_nombre?.slice(0, 3).toUpperCase()}
                                      size="sm"
                                    />
                                    <span className="font-medium text-white">
                                      {team.equipo_nombre}
                                    </span>
                                  </div>
                                </td>
                                <td className="px-6 py-3 text-right font-bold text-white tabular-nums">
                                  {team.puntos}
                                </td>
                                <td className="px-6 py-3 text-right text-slate-300 tabular-nums">
                                  {team.jugados}
                                </td>
                                <td className="px-6 py-3 text-right text-emerald-400 tabular-nums">
                                  {team.ganados}
                                </td>
                                <td className="px-6 py-3 text-right text-amber-400 tabular-nums">
                                  {team.empatados}
                                </td>
                                <td className="px-6 py-3 text-right text-red-400 tabular-nums">
                                  {team.perdidos}
                                </td>
                                <td className="px-6 py-3 text-right text-emerald-400 tabular-nums">
                                  {team.goles_favor}
                                </td>
                                <td className="px-6 py-3 text-right text-red-400 tabular-nums">
                                  {team.goles_contra}
                                </td>
                                <td className="px-6 py-3 text-right font-mono tabular-nums">
                                  <span className={cn(
                                    'font-semibold',
                                    team.diferencia_gol > 0 && 'text-emerald-400',
                                    team.diferencia_gol < 0 && 'text-red-400'
                                  )}>
                                    {team.diferencia_gol > 0 ? '+' : ''}{team.diferencia_gol}
                                  </span>
                                </td>
                                <td className="px-6 py-3">
                                  <div className="flex items-center gap-1">
                                    {team.forma?.split('').map((result, i) => (
                                      <Badge
                                        key={i}
                                        variant={
                                          result === 'G'
                                            ? 'success'
                                            : result === 'E'
                                              ? 'warning'
                                              : 'danger'
                                        }
                                        size="sm"
                                        className="px-1.5 py-0.5"
                                      >
                                        {result === 'G' ? 'V' : result === 'E' ? 'E' : 'D'}
                                      </Badge>
                                    ))}
                                  </div>
                                </td>
                              </tr>
                            ))}
                          </Fragment>
                        ))}
                        {standings?.posiciones.length === 0 && (
                          <tr>
                            <td colSpan={12} className="px-6 py-12 text-center text-slate-400">
                              No hay datos de posiciones disponibles
                            </td>
                          </tr>
                        )}
                      </tbody>
                    </table>
                  </div>
                </CardContent>
              </TabContent>

              {/* Tab 2: Fixture */}
              <TabContent value="matches" className="p-0">
                <CardContent className="p-0">
                  {matchesLoading && matches.length === 0 ? (
                    <div className="p-12 text-center text-slate-400">
                      <Loader2 className="w-8 h-8 animate-spin mx-auto mb-3" />
                      <p>Cargando fixture...</p>
                    </div>
                  ) : (
                    <>
                      {/* Selector compacto de jornada (cápsula) */}
                      <div className="px-6 py-4 border-b border-slate-800/50">
                        <div className="flex items-center gap-3">
                          <span className="text-xs font-semibold text-slate-400 uppercase tracking-wider">
                            Jornada
                          </span>
                          <div className="inline-flex items-center gap-1 bg-slate-950/80 border border-slate-800 rounded-xl p-1">
                            <button
                              onClick={() => handleJornadaChange('prev')}
                              disabled={
                                selectedJornadaFilter === 'Todas' ||
                                numericJornadas.length === 0 ||
                                jornadaIndex <= 0
                              }
                              aria-label="Jornada anterior"
                              className={cn(
                                'w-8 h-8 rounded-lg flex items-center justify-center transition-colors border border-transparent disabled:opacity-40 disabled:cursor-not-allowed',
                                'bg-slate-800 text-slate-400 hover:bg-slate-700 disabled:hover:bg-slate-800'
                              )}
                            >
                              <ChevronLeft className="w-4 h-4" />
                            </button>
                            <div className="relative" ref={jornadaMenuContainerRef}>
                              <button
                                ref={jornadaMenuTriggerRef}
                                onClick={() => setIsJornadaMenuOpen((prev) => !prev)}
                                disabled={numericJornadas.length === 0}
                                aria-label="Seleccionar jornada"
                                aria-haspopup="listbox"
                                aria-expanded={isJornadaMenuOpen}
                                className={cn(
                                  'flex items-center gap-1.5 px-3 h-8 text-center font-medium bg-transparent border-none focus:ring-0 outline-none',
                                  'text-slate-200 disabled:text-slate-500 disabled:cursor-not-allowed'
                                )}
                              >
                                {selectedJornadaFilter === 'Todas' ? 'Todas' : selectedJornadaFilter}
                                <ChevronDown className="w-4 h-4 text-slate-400" />
                              </button>
                              {isJornadaMenuOpen && (
                                <div
                                  role="listbox"
                                  className="absolute z-50 mt-1 w-full max-h-64 overflow-y-auto border border-slate-700/80 bg-slate-900 shadow-2xl rounded-xl p-1"
                                >
                                  <button
                                    type="button"
                                    role="option"
                                    ref={selectedJornadaFilter === 'Todas' ? selectedJornadaOptionRef : undefined}
                                    onClick={() => {
                                      setSelectedJornadaFilter('Todas');
                                      setIsJornadaMenuOpen(false);
                                    }}
                                    className={cn(
                                      'w-full cursor-pointer select-none text-left px-3 py-2 text-sm text-slate-200 rounded-lg',
                                      selectedJornadaFilter === 'Todas'
                                        ? 'bg-emerald-500/15 text-emerald-400 font-semibold'
                                        : 'hover:bg-slate-800'
                                    )}
                                  >
                                    Todas
                                  </button>
                                  {numericJornadas.map((jornada) => (
                                    <button
                                      type="button"
                                      key={jornada}
                                      role="option"
                                      ref={selectedJornadaFilter === jornada ? selectedJornadaOptionRef : undefined}
                                      onClick={() => {
                                        setSelectedJornadaFilter(jornada);
                                        setIsJornadaMenuOpen(false);
                                      }}
                                      className={cn(
                                        'w-full cursor-pointer select-none text-left px-3 py-2 text-sm text-slate-200 rounded-lg',
                                        selectedJornadaFilter === jornada
                                          ? 'bg-emerald-500/15 text-emerald-400 font-semibold'
                                          : 'hover:bg-slate-800'
                                      )}
                                      aria-selected={selectedJornadaFilter === jornada}
                                    >
                                      {jornada}
                                    </button>
                                  ))}
                                </div>
                              )}
                            </div>
                            <button
                              onClick={() => handleJornadaChange('next')}
                              disabled={
                                selectedJornadaFilter === 'Todas' ||
                                numericJornadas.length === 0 ||
                                jornadaIndex >= numericJornadas.length - 1
                              }
                              aria-label="Jornada siguiente"
                              className={cn(
                                'w-8 h-8 rounded-lg flex items-center justify-center transition-colors border border-transparent disabled:opacity-40 disabled:cursor-not-allowed',
                                'bg-slate-800 text-slate-400 hover:bg-slate-700 disabled:hover:bg-slate-800'
                              )}
                            >
                              <ChevronRight className="w-4 h-4" />
                            </button>
                          </div>
                          <span className="text-xs text-slate-500 tabular-nums">
                            {filteredMatches.length} partidos
                          </span>
                        </div>
                      </div>

                      {filteredMatches.length > 0 ? (
                        <div className="divide-y divide-slate-800/50">
                          {filteredMatches.map((m) => (
                            <MatchRow
                              key={m.id_partido}
                              match={m}
                              href={`/matches/${m.id_partido}`}
                            />
                          ))}
                        </div>
                      ) : (
                        <div className="p-12 text-center text-slate-400">
                          No hay partidos para esta jornada
                        </div>
                      )}
                      {matches.length === 0 && (
                        <div className="p-12 text-center text-slate-400">
                          No hay partidos registrados para este torneo
                        </div>
                      )}
                    </>
                  )}
                </CardContent>
              </TabContent>
            </TabsProvider>
          </Card>
        </>
      )}
        </div>
      </div>

      {competitions.length === 0 && !loading && (
        <Card className="glass text-center py-12">
          <CardContent>
            <Trophy className="w-12 h-12 text-slate-600 mx-auto mb-4" />
            <p className="text-slate-400">No hay competiciones activas</p>
          </CardContent>
        </Card>
      )}
    </div>
  );
}

function MatchRow({
  match,
  href,
}: {
  match: MatchBasicResponse;
  href?: string;
}) {
  const { local, visitante } = (() => {
    const l = match.juega.find((j) => j.tipo === 'local')?.equipo;
    const v = match.juega.find((j) => j.tipo === 'visitante')?.equipo;
    return {
      local: l ?? { nombre: 'Local', escudo_url: null },
      visitante: v ?? { nombre: 'Visitante', escudo_url: null },
    };
  })();
  const status = getMatchStatusLabel(match.estado);
  const tieneResultado =
    match.resultado_local !== null && match.resultado_visitante !== null;

  const dt = new Date(match.hora_inicio);
  const arFmt = (opts: Intl.DateTimeFormatOptions) =>
    new Intl.DateTimeFormat('es-AR', {
      timeZone: 'America/Argentina/Buenos_Aires',
      ...opts,
    }).format(dt);
  const fechaHora = `${arFmt({ day: '2-digit', month: '2-digit' })} · ${arFmt({
    hour: '2-digit',
    minute: '2-digit',
    hour12: false,
  })}`;

  const marcador = tieneResultado
    ? `${match.resultado_local} - ${match.resultado_visitante}`
    : 'vs';
  const marcadorTono = tieneResultado ? 'text-white' : 'text-slate-400';

  let estadoClass = 'px-2 py-0.5 rounded-full text-xs font-medium border';
  let estadoPulse = '';
  switch (match.estado) {
    case 'en_juego':
    case 'medio_tiempo':
      estadoClass += ' bg-emerald-950/50 text-emerald-400 border-emerald-900/50';
      estadoPulse = 'animate-pulse';
      break;
    case 'finalizado':
      estadoClass += ' bg-slate-800 text-slate-400 border-slate-700';
      break;
    case 'cancelado':
      estadoClass += ' bg-red-950/50 text-red-400 border-red-900/50';
      break;
    default:
      estadoClass += ' bg-slate-800/50 text-slate-500 border-slate-700/50';
      break;
  }

  const escudo = (src: string | null, nombre: string) => (
    <Avatar
      src={src}
      fallback={nombre.slice(0, 3).toUpperCase()}
      size="sm"
      className="w-6 h-6 object-contain"
    />
  );

  const rowContent = (
    <div className="grid grid-cols-1 md:grid-cols-[135px_1fr_110px] items-center gap-3 px-4 py-3 hover:bg-slate-800/35 transition-colors border-b border-slate-800/60">
      {/* Izquierda: fecha y hora */}
      <div className="text-xs text-slate-400 tabular-nums">{fechaHora}</div>

      {/* Centro: cruce simétrico */}
      <div className="grid grid-cols-[1fr_auto_1fr] items-center gap-3 w-full min-w-0">
        <div className="flex items-center justify-end gap-2.5 text-right min-w-0">
          {escudo(local.escudo_url, local.nombre)}
          <span className="text-sm font-medium text-slate-200 truncate">{local.nombre}</span>
        </div>
        <div className={`min-w-[76px] px-2.5 py-1 rounded-lg bg-slate-950/90 border border-slate-800 text-center font-mono text-sm font-bold tabular-nums ${marcadorTono}`}>
          {marcador}
        </div>
        <div className="flex items-center justify-start gap-2.5 text-left min-w-0">
          {escudo(visitante.escudo_url, visitante.nombre)}
          <span className="text-sm font-medium text-slate-200 truncate">{visitante.nombre}</span>
        </div>
      </div>

      {/* Derecha: estado */}
      <div className="text-right">
        <span className={`${estadoClass} ${estadoPulse}`}>{status.label}</span>
      </div>
    </div>
  );

  if (href) {
    return (
      <Link href={href} className="block">
        {rowContent}
      </Link>
    );
  }

  return (
    <div className="block cursor-pointer" onClick={() => {}}>
      {rowContent}
    </div>
  );
}
