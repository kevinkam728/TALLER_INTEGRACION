'use client';

import { useCallback, useEffect, useRef, useState } from 'react';
import { api } from '@/lib/api';
import { useWS } from '@/lib/ws-context';
import type {
  AdminSimulationSummary,
  BackendSimulatorActionResponse,
  BackendSimulatorStatusResponse,
  EventResponse,
  MatchBasicResponse,
  MatchDetailResponse,
  WSLiveSummary,
  WSMatchEvent,
  WSMatchLineups,
  WSMatchStats,
  WSMatchUpdate,
} from '@/lib/types';
import { getErrorMessage } from '@/components/admin/admin-utils';
import {
  buildEstadisticasFromRaw,
  buildStatsPatch,
  emptyStatsPair,
  extractRawStatsFromDetail,
  normalizeStatsPair,
  rawStatsEqual,
  updateStatValue,
  type EditableStatKey,
  type RawStatsPair,
  type StatsSide,
} from '@/lib/match-stats';

export type SimulatorEventType = 'gol' | 'tarjeta_amarilla' | 'tarjeta_roja';
export type SimulatorSide = 'local' | 'visitante';
export type SimulatorMessage = { type: 'ok' | 'error'; text: string } | null;
export type StatsSaveState = 'idle' | 'saving' | 'saved' | 'error';

const STATS_DEBOUNCE_MS = 350;

export function useAdminSimulator() {
  const { lastLiveMessage, liveMessageSeq } = useWS();
  const [demoMatches, setDemoMatches] = useState<MatchBasicResponse[]>([]);
  const [activeSims, setActiveSims] = useState<AdminSimulationSummary[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [selectedId, setSelectedId] = useState('new');
  const [autoPlay, setAutoPlay] = useState(false);
  const [intervalSeconds, setIntervalSeconds] = useState(2);
  const [sessionId, setSessionId] = useState<number | null>(null);
  const [status, setStatus] = useState<BackendSimulatorStatusResponse | null>(null);
  const [detail, setDetail] = useState<MatchDetailResponse | null>(null);
  const [busy, setBusy] = useState<string | null>(null);
  const [actionMessage, setActionMessage] = useState<SimulatorMessage>(null);
  const [rawStats, setRawStats] = useState<RawStatsPair | null>(null);
  const [statsSaveState, setStatsSaveState] = useState<StatsSaveState>('idle');
  const [statsError, setStatsError] = useState<string | null>(null);

  const sessionIdRef = useRef<number | null>(null);
  const rawStatsRef = useRef<RawStatsPair | null>(null);
  const confirmedStatsRef = useRef<RawStatsPair | null>(null);
  const statsDirtyRef = useRef(false);
  const statsSavingRef = useRef(false);
  const statsTimerRef = useRef<ReturnType<typeof setTimeout> | null>(null);
  const statsSeqRef = useRef(0);
  const processedWsSeqRef = useRef(0);

  const refreshLists = useCallback(async (initial = false) => {
    if (initial) setLoading(true);
    try {
      if (initial) setError(null);
      const [matchRes, simsRes] = await Promise.all([
        api.getMatches({ limit: 1000 }),
        api.getAdminSimulations(),
      ]);
      setDemoMatches(matchRes.partidos.filter((m) => m.espn_id?.startsWith('sim_')));
      setActiveSims(simsRes.simulaciones);
    } catch (err) {
      if (initial) {
        setError(getErrorMessage(err, 'No se pudieron cargar los partidos demo'));
      }
    } finally {
      if (initial) setLoading(false);
    }
  }, []);

  useEffect(() => {
    void Promise.resolve().then(() => refreshLists(true));
  }, [refreshLists]);

  const applySession = useCallback((
    incomingStatus: BackendSimulatorStatusResponse,
    incomingDetail: MatchDetailResponse,
    preserveLocalStats: boolean
  ) => {
    setStatus(incomingStatus);
    if (preserveLocalStats && (statsDirtyRef.current || statsSavingRef.current)) {
      const current = rawStatsRef.current;
      setDetail(current ? { ...incomingDetail, estadisticas: buildEstadisticasFromRaw(current) } : incomingDetail);
      return;
    }
    setDetail(incomingDetail);
    const raw = normalizeStatsPair(incomingStatus.stats)
      ?? extractRawStatsFromDetail(incomingDetail)
      ?? emptyStatsPair();
    rawStatsRef.current = raw;
    confirmedStatsRef.current = raw;
    statsDirtyRef.current = false;
    setRawStats(raw);
    setStatsSaveState('idle');
    setStatsError(null);
  }, []);

  const refreshSession = useCallback(async (id: number, preserveLocalStats = false) => {
    const [st, dt] = await Promise.all([
      api.getSimulatorMatchStatus(id),
      api.getMatch(id),
    ]);
    if (sessionIdRef.current !== id) return;
    applySession(st, dt, preserveLocalStats);
  }, [applySession]);

  useEffect(() => {
    sessionIdRef.current = sessionId;
    if (statsTimerRef.current) {
      clearTimeout(statsTimerRef.current);
      statsTimerRef.current = null;
    }
    statsSeqRef.current += 1;
    statsDirtyRef.current = false;
    statsSavingRef.current = false;
    void Promise.resolve().then(() => {
      setStatsSaveState('idle');
      setStatsError(null);
      if (sessionId == null) {
        rawStatsRef.current = null;
        confirmedStatsRef.current = null;
        setStatus(null);
        setDetail(null);
        setRawStats(null);
      }
    });

    if (sessionId == null) {
      return;
    }

    let cancelled = false;
    void (async () => {
      try {
        const [st, dt] = await Promise.all([
          api.getSimulatorMatchStatus(sessionId),
          api.getMatch(sessionId),
        ]);
        if (cancelled || sessionIdRef.current !== sessionId) return;
        applySession(st, dt, false);
      } catch (err) {
        if (!cancelled && sessionIdRef.current === sessionId) {
          setActionMessage({
            type: 'error',
            text: getErrorMessage(err, 'No se pudo cargar el partido demo'),
          });
        }
      }
    })();
    return () => {
      cancelled = true;
    };
  }, [sessionId, applySession]);

  useEffect(() => {
    return () => {
      if (statsTimerRef.current) clearTimeout(statsTimerRef.current);
    };
  }, []);

  function scheduleStatsFlush() {
    if (statsTimerRef.current) clearTimeout(statsTimerRef.current);
    statsTimerRef.current = setTimeout(() => {
      statsTimerRef.current = null;
      void flushStats();
    }, STATS_DEBOUNCE_MS);
  }

  async function flushStats() {
    const id = sessionIdRef.current;
    const next = rawStatsRef.current;
    if (!id || !next) return;
    if (statsSavingRef.current) {
      scheduleStatsFlush();
      return;
    }
    const base = confirmedStatsRef.current ?? next;
    const patch = buildStatsPatch(base, next);
    if (Object.keys(patch).length === 0) {
      statsDirtyRef.current = false;
      setStatsSaveState('saved');
      return;
    }

    const seq = ++statsSeqRef.current;
    statsSavingRef.current = true;
    setStatsSaveState('saving');
    setStatsError(null);
    try {
      const res = await api.updateSimulatorStats(id, patch);
      if (seq !== statsSeqRef.current || sessionIdRef.current !== id) return;
      const serverPair = normalizeStatsPair(res.stats) ?? next;
      confirmedStatsRef.current = serverPair;
      const current = rawStatsRef.current ?? next;
      if (rawStatsEqual(current, next)) {
        rawStatsRef.current = serverPair;
        statsDirtyRef.current = false;
        setRawStats(serverPair);
        setDetail((prev) =>
          prev
            ? {
                ...prev,
                estadisticas:
                  res.estadisticas && res.estadisticas.length > 0
                    ? res.estadisticas
                    : buildEstadisticasFromRaw(serverPair),
              }
            : prev
        );
        setStatsSaveState('saved');
      } else {
        statsDirtyRef.current = true;
        scheduleStatsFlush();
        setStatsSaveState('saving');
      }
    } catch (err) {
      if (seq !== statsSeqRef.current || sessionIdRef.current !== id) return;
      if (statsTimerRef.current) {
        clearTimeout(statsTimerRef.current);
        statsTimerRef.current = null;
      }
      const fallback = confirmedStatsRef.current ?? base;
      rawStatsRef.current = fallback;
      statsDirtyRef.current = false;
      setRawStats(fallback);
      setDetail((prev) =>
        prev ? { ...prev, estadisticas: buildEstadisticasFromRaw(fallback) } : prev
      );
      setStatsError(getErrorMessage(err, 'No se pudieron guardar las estadísticas'));
      setStatsSaveState('error');
    } finally {
      if (seq === statsSeqRef.current) statsSavingRef.current = false;
    }
  }

  function handleSelect(value: string) {
    if (value === selectedId) return;
    if (statsTimerRef.current) {
      clearTimeout(statsTimerRef.current);
      statsTimerRef.current = null;
      void flushStats();
    }
    setActionMessage(null);
    setSelectedId(value);
    const nextId = value === 'new' ? null : Number(value);
    sessionIdRef.current = nextId;
    setSessionId(nextId);
  }

  const runAction = async (
    key: string,
    successText: string,
    fn: () => Promise<BackendSimulatorActionResponse>
  ) => {
    setBusy(key);
    setActionMessage(null);
    try {
      const res = await fn();
      const id = res.match_id;
      if (sessionIdRef.current !== id) {
        sessionIdRef.current = id;
        setSelectedId(String(id));
        setSessionId(id);
      }
      await refreshSession(id, false);
      if (key === 'start') await refreshLists();
      setActionMessage({ type: 'ok', text: successText });
    } catch (err) {
      setActionMessage({ type: 'error', text: getErrorMessage(err, 'Error en la simulación') });
    } finally {
      setBusy(null);
    }
  };

  const handleStart = () => {
    const matchId = selectedId === 'new' ? undefined : Number(selectedId);
    void runAction('start', 'Simulación iniciada', () =>
      api.startSimulatorMatch({
        match_id: matchId,
        auto_play: autoPlay,
        interval_seconds: intervalSeconds,
      })
    );
  };

  const handleTick = (steps: number) => {
    if (!sessionId) return;
    void runAction(`tick-${steps}`, `Simulación avanzada +${steps}'`, () =>
      api.tickSimulatorMatch(sessionId, steps)
    );
  };

  const handleInject = (tipo: SimulatorEventType, origen: SimulatorSide) => {
    if (!sessionId) return;
    const labels: Record<SimulatorEventType, string> = {
      gol: 'Gol inyectado',
      tarjeta_amarilla: 'Tarjeta amarilla inyectada',
      tarjeta_roja: 'Tarjeta roja inyectada',
    };
    void runAction(`inject-${tipo}-${origen}`, labels[tipo], () =>
      api.injectSimulatorEvent(sessionId, { tipo, origen })
    );
  };

  const handleHalftime = () => {
    if (!sessionId) return;
    void runAction('halftime', 'Entretiempo aplicado', () =>
      api.halftimeSimulatorMatch(sessionId)
    );
  };

  const handleFinish = () => {
    if (!sessionId) return;
    void runAction('finish', 'Simulación finalizada', () =>
      api.finishSimulatorMatch(sessionId)
    );
  };

  const handlePause = () => {
    if (!sessionId) return;
    void runAction('pause', 'Auto-play pausado', () => api.stopSimulatorMatch(sessionId));
  };

  const handleResume = () => {
    if (!sessionId) return;
    void runAction('resume', 'Auto-play reanudado', () =>
      api.startSimulatorMatch({
        match_id: sessionId,
        auto_play: true,
        interval_seconds: intervalSeconds,
      })
    );
  };

  const handleReset = async () => {
    if (!sessionId) return;
    setBusy('reset');
    setActionMessage(null);
    try {
      await api.resetSimulatorMatch(sessionId);
      sessionIdRef.current = null;
      setSessionId(null);
      setSelectedId('new');
      setActionMessage({ type: 'ok', text: 'Simulación reiniciada' });
      await refreshLists();
    } catch (err) {
      setActionMessage({ type: 'error', text: getErrorMessage(err, 'No se pudo reiniciar') });
    } finally {
      setBusy(null);
    }
  };

  const updateStat = (side: StatsSide, key: EditableStatKey, value: number) => {
    if (!sessionId) return;
    const prev = rawStatsRef.current ?? emptyStatsPair();
    const next = updateStatValue(prev, side, key, value);
    if (rawStatsEqual(prev, next)) return;
    rawStatsRef.current = next;
    statsDirtyRef.current = true;
    setRawStats(next);
    setDetail((current) =>
      current ? { ...current, estadisticas: buildEstadisticasFromRaw(next) } : current
    );
    setStatsSaveState('saving');
    setStatsError(null);
    scheduleStatsFlush();
  };

  const handleGenerateLineups = async () => {
    if (!sessionId) return;
    setBusy('lineups');
    setActionMessage(null);
    try {
      const res = await api.generateRandomSimulatorLineups(sessionId);
      if (sessionIdRef.current === sessionId) {
        setDetail((prev) => (prev ? { ...prev, alineaciones: res.alineaciones } : prev));
        setStatus((prev) => (prev ? { ...prev, alineaciones: res.alineaciones } : prev));
        await refreshSession(sessionId, true);
      }
      setActionMessage({ type: 'ok', text: 'Alineaciones aleatorias generadas' });
    } catch (err) {
      setActionMessage({
        type: 'error',
        text: getErrorMessage(err, 'No se pudieron generar las alineaciones'),
      });
    } finally {
      setBusy(null);
    }
  };

  const isRunning = Boolean(sessionId && status?.auto_play && status.state === 'running');
  const pollMs = Math.max(1000, Math.round((status?.interval_seconds ?? intervalSeconds) * 1000));

  useEffect(() => {
    if (!sessionId || !isRunning) return;
    const timer = setInterval(() => {
      void refreshSession(sessionId, true).catch(() => {});
    }, pollMs);
    return () => clearInterval(timer);
  }, [sessionId, isRunning, pollMs, refreshSession]);

  useEffect(() => {
    if (!lastLiveMessage || liveMessageSeq <= processedWsSeqRef.current) return;
    processedWsSeqRef.current = liveMessageSeq;
    const msg = lastLiveMessage;
    const currentId = sessionIdRef.current;

    const patchStatusFromMatch = (partial: Partial<MatchBasicResponse>) => {
      if (partial.minuto_juego == null && partial.resultado_local == null
        && partial.resultado_visitante == null && partial.estado == null) return;
      setStatus((prev) => {
        if (!prev) return prev;
        const next: BackendSimulatorStatusResponse = {
          ...prev,
          current_minute: partial.minuto_juego ?? prev.current_minute,
          goals_local: partial.resultado_local ?? prev.goals_local,
          goals_visitante: partial.resultado_visitante ?? prev.goals_visitante,
        };
        if (partial.estado === 'finalizado') {
          next.state = 'stopped';
          next.auto_play = false;
        }
        return next;
      });
    };

    if (msg.type === 'live_summary') {
      const summary = msg as WSLiveSummary;
      if (summary.matches.some((m) => typeof m.espn_id === 'string' && m.espn_id.startsWith('sim_'))) {
        void Promise.resolve().then(() => refreshLists());
      }
      return;
    }

    if (msg.type === 'match_update') {
      const update = msg as WSMatchUpdate;
      const partial = update.match as Partial<MatchBasicResponse>;
      if (currentId == null || partial.id_partido !== currentId) return;
      setDetail((prev) => (prev ? { ...prev, ...(partial as Partial<MatchDetailResponse>) } : prev));
      patchStatusFromMatch(partial);
      return;
    }

    if (msg.type === 'match_event') {
      const eventMsg = msg as WSMatchEvent;
      if (currentId == null || eventMsg.match_id !== currentId) return;
      const ev = eventMsg.event as EventResponse;
      setDetail((prev) => {
        if (!prev) return prev;
        const existing = prev.eventos ?? [];
        const duplicate = existing.some(
          (e) => e.nro_evento === ev.nro_evento && e.descripcion === ev.descripcion
        );
        return {
          ...prev,
          minuto_juego: ev.minuto ?? prev.minuto_juego,
          eventos: duplicate ? existing : [...existing, ev],
        };
      });
      setStatus((prev) =>
        prev ? { ...prev, current_minute: ev.minuto ?? prev.current_minute } : prev
      );
      return;
    }

    if (msg.type === 'match_stats') {
      const statsMsg = msg as WSMatchStats;
      if (currentId == null || statsMsg.match_id !== currentId) return;
      const partial = (statsMsg.match ?? {}) as Partial<MatchBasicResponse>;
      const dirty = statsDirtyRef.current || statsSavingRef.current || statsTimerRef.current !== null;
      if (!dirty) {
        const incomingRaw = normalizeStatsPair(statsMsg.stats);
        if (incomingRaw) {
          rawStatsRef.current = incomingRaw;
          confirmedStatsRef.current = incomingRaw;
          void Promise.resolve().then(() => setRawStats(incomingRaw));
        }
        setDetail((prev) => {
          if (!prev) return prev;
          return {
            ...prev,
            ...(partial as Partial<MatchDetailResponse>),
            estadisticas:
              statsMsg.estadisticas && statsMsg.estadisticas.length > 0
                ? statsMsg.estadisticas
                : incomingRaw
                  ? buildEstadisticasFromRaw(incomingRaw)
                  : prev.estadisticas,
          };
        });
      } else {
        setDetail((prev) =>
          prev ? { ...prev, ...(partial as Partial<MatchDetailResponse>) } : prev
        );
      }
      patchStatusFromMatch(partial);
      return;
    }

    if (msg.type === 'match_lineups') {
      const lineupsMsg = msg as WSMatchLineups;
      if (currentId == null || lineupsMsg.match_id !== currentId) return;
      const partial = (lineupsMsg.match ?? {}) as Partial<MatchBasicResponse>;
      setDetail((prev) =>
        prev
          ? {
              ...prev,
              ...(partial as Partial<MatchDetailResponse>),
              alineaciones: lineupsMsg.alineaciones ?? prev.alineaciones,
            }
          : prev
      );
      setStatus((prev) =>
        prev && lineupsMsg.alineaciones
          ? { ...prev, alineaciones: lineupsMsg.alineaciones }
          : prev
      );
      patchStatusFromMatch(partial);
    }
  }, [lastLiveMessage, liveMessageSeq, refreshLists]);

  return {
    demoMatches,
    activeSims,
    loading,
    error,
    selectedId,
    handleSelect,
    autoPlay,
    setAutoPlay,
    intervalSeconds,
    setIntervalSeconds,
    sessionId,
    status,
    detail,
    busy,
    actionMessage,
    rawStats,
    statsSaveState,
    statsError,
    updateStat,
    refreshLists,
    handleStart,
    handleTick,
    handleInject,
    handleHalftime,
    handleFinish,
    handlePause,
    handleResume,
    handleReset,
    handleGenerateLineups,
  };
}
