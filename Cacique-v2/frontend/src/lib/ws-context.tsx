'use client';

import React, { createContext, useContext, useState, useEffect, useCallback, useRef, ReactNode } from 'react';
import { api } from '@/lib/api';
import type { WSMessage } from '@/lib/types';

interface WSContextType {
  liveConnected: boolean;
  /** Último payload recibido por el socket global `/ws/live`. */
  lastLiveMessage: WSMessage | null;
  /** Secuencia incremental para distinguir payloads repetidos. */
  liveMessageSeq: number;
  matchConnected: boolean;
  currentMatchId: number | null;
  connectMatch: (idPartido: number, onMessage: (msg: WSMessage) => void) => void;
  disconnectMatch: () => void;
}

const WSContext = createContext<WSContextType | undefined>(undefined);

// En desarrollo React StrictMode monta, desmonta y vuelve a montar el provider.
// El cierre se difiere para que el remontaje reutilice el socket en CONNECTING
// en lugar de abrir una segunda conexión a `/ws/live`.
const CLEANUP_DELAY_MS = 50;
let pendingCleanup: ReturnType<typeof setTimeout> | null = null;
let pendingMatchCleanup: { id: number; timer: ReturnType<typeof setTimeout> } | null = null;

function cancelPendingCleanup() {
  if (pendingCleanup !== null) {
    clearTimeout(pendingCleanup);
    pendingCleanup = null;
  }
}

function scheduleCleanup() {
  cancelPendingCleanup();
  pendingCleanup = setTimeout(() => {
    pendingCleanup = null;
    api.disconnectWS('live');
  }, CLEANUP_DELAY_MS);
}

// Cancela el cierre diferido de un partido sólo si es el mismo id: si se
// navega a otro partido, el socket anterior debe cerrarse igualmente.
function cancelPendingMatchCleanup(idPartido: number) {
  if (pendingMatchCleanup === null || pendingMatchCleanup.id !== idPartido) return;
  clearTimeout(pendingMatchCleanup.timer);
  pendingMatchCleanup = null;
}

function scheduleMatchCleanup(idPartido: number) {
  if (pendingMatchCleanup !== null) {
    clearTimeout(pendingMatchCleanup.timer);
  }
  pendingMatchCleanup = {
    id: idPartido,
    timer: setTimeout(() => {
      pendingMatchCleanup = null;
      api.disconnectWS(`match-${idPartido}`);
    }, CLEANUP_DELAY_MS),
  };
}

export function WSProvider({ children }: { children: ReactNode }) {
  const [liveConnected, setLiveConnected] = useState(false);
  const [lastLiveMessage, setLastLiveMessage] = useState<WSMessage | null>(null);
  const [liveMessageSeq, setLiveMessageSeq] = useState(0);
  const [matchConnected, setMatchConnected] = useState(false);
  const [currentMatchId, setCurrentMatchId] = useState<number | null>(null);
  // Ref para que disconnectMatch tenga identidad estable y no re-dispare el
  // efecto del detalle de partido cada vez que cambia currentMatchId.
  const currentMatchIdRef = useRef<number | null>(null);

  // Conexión única a `/ws/live` a nivel de aplicación: se abre una sola vez y
  // sobrevive a la navegación entre páginas porque el provider vive en el layout.
  useEffect(() => {
    let active = true;
    cancelPendingCleanup();

    setLiveConnected(api.isWSConnected('live'));

    api.connectLiveWS(
      (msg) => {
        if (!active) return;
        setLastLiveMessage(msg);
        setLiveMessageSeq((seq) => seq + 1);
      },
      () => {
        if (active) setLiveConnected(false);
      },
      () => {
        if (active) setLiveConnected(false);
      },
      () => {
        if (active) setLiveConnected(true);
      }
    ).catch(() => {});

    return () => {
      active = false;
      scheduleCleanup();
    };
  }, []);

  const connectMatch = useCallback((idPartido: number, onMessage: (msg: WSMessage) => void) => {
    // Reutilizar el socket si el remontaje es del mismo partido (StrictMode).
    cancelPendingMatchCleanup(idPartido);
    const previousId = currentMatchIdRef.current;
    if (previousId !== null && previousId !== idPartido) {
      api.disconnectWS(`match-${previousId}`);
    }
    currentMatchIdRef.current = idPartido;

    api.connectMatchWS(
      idPartido,
      onMessage,
      () => setMatchConnected(false),
      () => setMatchConnected(false),
      () => setMatchConnected(true)
    ).catch(() => {});
    setCurrentMatchId(idPartido);
  }, []);

  const disconnectMatch = useCallback(() => {
    const idPartido = currentMatchIdRef.current;
    currentMatchIdRef.current = null;
    if (idPartido !== null) {
      // Cortar callbacks ya: el cierre del socket se difiere sólo para
      // reutilizarlo si React lo remonta de inmediato.
      api.detachWS(`match-${idPartido}`);
      scheduleMatchCleanup(idPartido);
    }
    setCurrentMatchId(null);
    setMatchConnected(false);
  }, []);

  return (
    <WSContext.Provider value={{
      liveConnected,
      lastLiveMessage,
      liveMessageSeq,
      matchConnected,
      currentMatchId,
      connectMatch,
      disconnectMatch,
    }}>
      {children}
    </WSContext.Provider>
  );
}

export function useWS() {
  const context = useContext(WSContext);
  if (context === undefined) {
    throw new Error('useWS must be used within a WSProvider');
  }
  return context;
}
