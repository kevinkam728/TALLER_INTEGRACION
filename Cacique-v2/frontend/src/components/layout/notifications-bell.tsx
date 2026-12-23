'use client';

import { useCallback, useEffect, useRef, useState } from 'react';
import Link from 'next/link';
import { usePathname, useRouter } from 'next/navigation';
import {
  Bell,
  CheckCheck,
  Clock,
  Loader2,
  Newspaper,
  RefreshCw,
  Trophy,
} from 'lucide-react';
import { api } from '@/lib/api';
import { useAuth } from '@/lib/auth-context';
import { useWS } from '@/lib/ws-context';
import type { NotificationItem, NotificationsResponse, WSMessage } from '@/lib/types';
import { cn } from '@/lib/utils';
import { Button } from '@/components/ui/button';

const TZ_AR = 'America/Argentina/Buenos_Aires';
const POLL_INTERVAL_MS = 60_000;
const OPEN_REFRESH_THRESHOLD_MS = 20_000;
const READ_STORAGE_PREFIX = 'cacique_notif_read:';
const MAX_READ_IDS = 300;
const NOTIFICATIONS_LIMIT = 30;

type NotificationTab = 'all' | 'match' | 'news';

interface EquipoMeta {
  nombre?: string;
  escudo_url?: string | null;
}

interface MatchMeta {
  estado: string | null;
  resultadoLocal: number | null;
  resultadoVisitante: number | null;
  minutoJuego: number | null;
  equipoLocal: EquipoMeta | null;
  equipoVisitante: EquipoMeta | null;
  competicion: string | null;
}

function getReadStorageKey(userId: number): string {
  return `${READ_STORAGE_PREFIX}${userId}`;
}

function loadReadIds(userId: number): Set<string> {
  try {
    const raw = localStorage.getItem(getReadStorageKey(userId));
    if (!raw) return new Set();
    const parsed: unknown = JSON.parse(raw);
    if (!Array.isArray(parsed)) return new Set();
    return new Set(
      parsed
        .filter((value): value is string => typeof value === 'string')
        .slice(-MAX_READ_IDS)
    );
  } catch {
    return new Set();
  }
}

function persistReadIds(userId: number, ids: Set<string>): void {
  try {
    const values = Array.from(ids).slice(-MAX_READ_IDS);
    localStorage.setItem(getReadStorageKey(userId), JSON.stringify(values));
  } catch {
    // localStorage puede estar bloqueado o lleno: la lectura sigue en memoria.
  }
}

function asRecord(value: unknown): Record<string, unknown> | null {
  if (typeof value !== 'object' || value === null || Array.isArray(value)) return null;
  return value as Record<string, unknown>;
}

function asString(value: unknown): string | null {
  return typeof value === 'string' && value.trim().length > 0 ? value : null;
}

function asNumber(value: unknown): number | null {
  return typeof value === 'number' && Number.isFinite(value) ? value : null;
}

function parseEquipoMeta(value: unknown): EquipoMeta | null {
  const record = asRecord(value);
  if (!record) return null;
  return {
    nombre: asString(record.nombre) ?? undefined,
    escudo_url: asString(record.escudo_url) ?? null,
  };
}

function leerMatchMeta(item: NotificationItem): MatchMeta {
  const meta = asRecord(item.metadata) ?? {};
  return {
    estado: asString(meta.estado),
    resultadoLocal: asNumber(meta.resultado_local),
    resultadoVisitante: asNumber(meta.resultado_visitante),
    minutoJuego: asNumber(meta.minuto_juego),
    equipoLocal: parseEquipoMeta(meta.equipo_local),
    equipoVisitante: parseEquipoMeta(meta.equipo_visitante),
    competicion: asString(meta.competicion),
  };
}

function getNotificationReadKey(item: NotificationItem): string {
  if (
    item.tipo === 'match' &&
    item.es_en_vivo &&
    typeof item.match_id === 'number'
  ) {
    const meta = leerMatchMeta(item);
    const marcador = `${meta.resultadoLocal ?? 0}-${meta.resultadoVisitante ?? 0}`;
    // La clave cambia cuando cambia el marcador (nuevo gol) o cuando el partido
    // pasa a vivo, manteniendo leído el mismo resultado mientras no cambie.
    return `match:${item.match_id}:live:${marcador}`;
  }
  return item.id;
}

function formatRelativeTimeEs(iso: string): string {
  const fecha = new Date(iso);
  const ms = fecha.getTime();
  if (Number.isNaN(ms)) return '';
  const ahora = Date.now();
  const diff = ms - ahora;

  if (diff > 0) {
    const minutosFuturos = Math.floor(diff / 60_000);
    if (minutosFuturos < 1) return 'en un momento';
    if (minutosFuturos < 60) return `en ${minutosFuturos} min`;
    const horasFuturas = Math.floor(minutosFuturos / 60);
    if (horasFuturas < 24) return `en ${horasFuturas} h`;
    return `en ${Math.floor(horasFuturas / 24)} d`;
  }

  const minutos = Math.floor(Math.max(0, -diff) / 60_000);
  if (minutos < 1) return 'hace un momento';
  if (minutos < 60) return `hace ${minutos} min`;
  const horas = Math.floor(minutos / 60);
  if (horas < 24) return `hace ${horas} h`;
  const dias = Math.floor(horas / 24);
  if (dias < 30) return `hace ${dias} d`;
  return fecha.toLocaleDateString('es-AR', {
    day: '2-digit',
    month: '2-digit',
    timeZone: TZ_AR,
  });
}

function formatMatchTime(iso: string): string {
  const fecha = new Date(iso);
  if (Number.isNaN(fecha.getTime())) return '';
  const hora = fecha.toLocaleTimeString('es-AR', {
    hour: '2-digit',
    minute: '2-digit',
    hour12: false,
    timeZone: TZ_AR,
  });
  const dia = fecha.toLocaleDateString('es-AR', {
    day: '2-digit',
    month: '2-digit',
    timeZone: TZ_AR,
  });
  const hoy = new Date().toLocaleDateString('es-AR', {
    day: '2-digit',
    month: '2-digit',
    timeZone: TZ_AR,
  });
  return dia === hoy ? hora : `${dia} ${hora}`;
}

function esPartidoFavorito(
  partido: { id_partido?: number | null; juega?: unknown },
  favoriteTeamIds: Set<number>,
  favoriteMatchIds: Set<number>
): boolean {
  if (typeof partido.id_partido === 'number' && favoriteMatchIds.has(partido.id_partido)) {
    return true;
  }
  if (!Array.isArray(partido.juega)) return false;
  return partido.juega.some((juega) => {
    const registro = asRecord(juega);
    if (!registro) return false;
    if (typeof registro.id_equipo === 'number' && favoriteTeamIds.has(registro.id_equipo)) {
      return true;
    }
    const equipo = asRecord(registro.equipo);
    return typeof equipo?.id_equipo === 'number' && favoriteTeamIds.has(equipo.id_equipo);
  });
}

function mensajeAfectaFavorito(
  msg: WSMessage,
  data: NotificationsResponse | null
): boolean {
  if (!data) return false;
  const favoriteTeamIds = new Set<number>();
  const favoriteMatchIds = new Set<number>();
  for (const item of data.items) {
    favoriteTeamIds.add(item.equipo_favorito.id_equipo);
    if (item.tipo === 'match' && typeof item.match_id === 'number') {
      favoriteMatchIds.add(item.match_id);
    }
  }
  if (favoriteTeamIds.size === 0 && favoriteMatchIds.size === 0) return false;

  switch (msg.type) {
    case 'match_update':
      return esPartidoFavorito(msg.match, favoriteTeamIds, favoriteMatchIds);
    case 'match_event': {
      if (typeof msg.match_id === 'number' && favoriteMatchIds.has(msg.match_id)) {
        return true;
      }
      return (
        typeof msg.event.equipo_id === 'number' &&
        favoriteTeamIds.has(msg.event.equipo_id)
      );
    }
    case 'live_summary':
    case 'live_snapshot':
      return msg.matches.some((partido) =>
        esPartidoFavorito(
          { id_partido: partido.id_partido, juega: partido.juega },
          favoriteTeamIds,
          favoriteMatchIds
        )
      );
    default:
      return false;
  }
}

function TeamCrest({
  src,
  name,
  className,
}: {
  src?: string | null;
  name: string;
  className?: string;
}) {
  const [imageFailed, setImageFailed] = useState(false);
  const showImage = Boolean(src) && !imageFailed;

  if (!showImage) {
    return (
      <span
        aria-hidden="true"
        className={cn(
          'flex h-4 w-4 shrink-0 items-center justify-center rounded-full bg-white/10 text-[9px] font-bold uppercase text-slate-300',
          className
        )}
      >
        {name.trim().charAt(0) || '?'}
      </span>
    );
  }

  return (
    // eslint-disable-next-line @next/next/no-img-element
    <img
      src={src ?? undefined}
      alt=""
      className={cn('h-4 w-4 shrink-0 object-contain', className)}
      loading="lazy"
      onError={() => setImageFailed(true)}
    />
  );
}

function MatchNotificationContent({ item }: { item: NotificationItem }) {
  const meta = leerMatchMeta(item);
  const favorito = item.equipo_favorito;
  const local = meta.equipoLocal?.nombre ?? 'Local';
  const visitante = meta.equipoVisitante?.nombre ?? 'Visitante';
  const tieneEquipos = Boolean(meta.equipoLocal?.nombre && meta.equipoVisitante?.nombre);
  const liga = meta.competicion ?? (item.subtitulo.split('·')[0]?.trim() || 'Fútbol');
  const esEnVivo = item.es_en_vivo || item.categoria === 'live';
  const esFinalizado = item.categoria === 'finished';
  const relativo = formatRelativeTimeEs(item.timestamp);
  const marcador =
    meta.resultadoLocal !== null && meta.resultadoVisitante !== null
      ? `${meta.resultadoLocal} - ${meta.resultadoVisitante}`
      : null;

  if (esEnVivo) {
    const minuto =
      meta.minutoJuego !== null
        ? `${meta.minutoJuego}'`
        : meta.estado === 'medio_tiempo'
          ? 'ET'
          : 'En vivo';

    return (
      <div className="flex w-full items-start gap-2.5">
        <div className="flex h-9 w-9 shrink-0 items-center justify-center rounded-lg border border-red-500/20 bg-red-500/10">
          <TeamCrest
            src={favorito.escudo_url}
            name={favorito.nombre}
            className="h-5 w-5"
          />
        </div>
        <div className="min-w-0 flex-1">
          <div className="flex items-center justify-between gap-2">
            <div className="flex min-w-0 items-center gap-1.5">
              <span className="relative flex h-1.5 w-1.5 shrink-0" aria-hidden="true">
                <span className="absolute inline-flex h-full w-full animate-ping rounded-full bg-red-400 opacity-60" />
                <span className="relative inline-flex h-1.5 w-1.5 rounded-full bg-red-400" />
              </span>
              <span className="shrink-0 rounded-full border border-red-500/20 bg-red-500/15 px-1.5 py-px text-[9px] font-bold uppercase tracking-wide text-red-300">
                EN VIVO
              </span>
              <span className="truncate text-[11px] text-slate-400">{favorito.nombre}</span>
            </div>
            <span className="shrink-0 text-[10px] text-slate-500">{relativo}</span>
          </div>

          {tieneEquipos ? (
            <div className="mt-1.5 grid grid-cols-[minmax(0,1fr)_auto_minmax(0,1fr)] items-center gap-2">
              <span className="truncate text-xs font-medium text-slate-100">{local}</span>
              <span className="rounded-md border border-white/10 bg-white/[0.04] px-2 py-0.5 text-sm font-bold tabular-nums text-white">
                {marcador ?? 'vs'}
              </span>
              <span className="truncate text-right text-xs font-medium text-slate-100">
                {visitante}
              </span>
            </div>
          ) : (
            <p className="mt-1.5 truncate text-xs font-medium text-slate-100">{item.titulo}</p>
          )}

          <div className="mt-1.5 flex items-center justify-between gap-2 text-[10px] text-slate-500">
            <span className="truncate">{liga}</span>
            <span className="shrink-0 font-medium tabular-nums text-red-300/90">{minuto}</span>
          </div>
        </div>
      </div>
    );
  }

  const estadoLabel = esFinalizado ? 'Final' : 'Próximo';
  const horario = formatMatchTime(item.timestamp);

  return (
    <div className="flex w-full items-start gap-2.5">
      <div
        className={cn(
          'flex h-9 w-9 shrink-0 items-center justify-center rounded-lg border',
          esFinalizado
            ? 'border-amber-500/20 bg-amber-500/10 text-amber-300/80'
            : 'border-emerald-500/20 bg-emerald-500/10 text-emerald-300/80'
        )}
      >
        {esFinalizado ? (
          <Trophy className="h-4 w-4" aria-hidden="true" />
        ) : (
          <Clock className="h-4 w-4" aria-hidden="true" />
        )}
      </div>
      <div className="min-w-0 flex-1">
        <div className="flex items-center justify-between gap-2">
          <div className="flex min-w-0 items-center gap-1.5">
            <TeamCrest src={favorito.escudo_url} name={favorito.nombre} />
            <span className="truncate text-[11px] text-slate-400">{favorito.nombre}</span>
            <span className="shrink-0 rounded-full border border-white/10 bg-white/[0.03] px-1.5 py-px text-[9px] font-medium uppercase tracking-wide text-slate-400">
              {estadoLabel}
            </span>
          </div>
          <span className="shrink-0 text-[10px] text-slate-500">{relativo}</span>
        </div>

        <div className="mt-1.5 flex items-center justify-between gap-2">
          <p className="min-w-0 truncate text-xs font-medium text-slate-100">
            {tieneEquipos ? (
              <>
                {local} <span className="text-slate-500">vs</span> {visitante}
              </>
            ) : (
              item.titulo
            )}
          </p>
          {esFinalizado ? (
            <span className="shrink-0 rounded-md border border-white/10 bg-white/[0.04] px-2 py-0.5 text-xs font-bold tabular-nums text-slate-100">
              {marcador ?? '-'}
            </span>
          ) : (
            <span className="shrink-0 rounded-md border border-emerald-500/20 bg-emerald-500/10 px-2 py-0.5 text-xs font-semibold tabular-nums text-emerald-300">
              {horario || '--:--'}
            </span>
          )}
        </div>

        <div className="mt-1.5 flex items-center justify-between gap-2 text-[10px] text-slate-500">
          <span className="truncate">{liga}</span>
          <span className="shrink-0">{esFinalizado ? 'Finalizado' : 'Programado'}</span>
        </div>
      </div>
    </div>
  );
}

function NewsNotificationContent({
  item,
  imageFailed,
  onImageError,
}: {
  item: NotificationItem;
  imageFailed: boolean;
  onImageError: () => void;
}) {
  const meta = asRecord(item.metadata);
  const liga =
    asString(meta?.liga_nombre) ?? (item.subtitulo.split('·')[0]?.trim() || 'Fútbol');
  const showImage = Boolean(item.imagen_url) && !imageFailed;

  return (
    <div className="flex w-full items-start gap-2.5">
      <div className="relative h-12 w-16 shrink-0 overflow-hidden rounded-md border border-white/10 bg-slate-900">
        {showImage ? (
          // eslint-disable-next-line @next/next/no-img-element
          <img
            src={item.imagen_url ?? undefined}
            alt=""
            className="h-full w-full object-cover"
            loading="lazy"
            onError={onImageError}
          />
        ) : (
          <div className="flex h-full w-full items-center justify-center bg-white/[0.03]">
            <Newspaper className="h-5 w-5 text-slate-500" aria-hidden="true" />
          </div>
        )}
      </div>
      <div className="min-w-0 flex-1">
        <p className="line-clamp-2 text-[13px] font-semibold leading-snug text-slate-100">
          {item.titulo}
        </p>
        <div className="mt-1.5 flex min-w-0 items-center gap-1.5 text-[10px] text-slate-500">
          <TeamCrest
            src={item.equipo_favorito.escudo_url}
            name={item.equipo_favorito.nombre}
            className="h-3.5 w-3.5"
          />
          <span className="truncate text-slate-400">{item.equipo_favorito.nombre}</span>
          <span aria-hidden="true" className="shrink-0">
            ·
          </span>
          <span className="truncate">{liga}</span>
          <span aria-hidden="true" className="shrink-0">
            ·
          </span>
          <span className="shrink-0 whitespace-nowrap">
            {formatRelativeTimeEs(item.timestamp)}
          </span>
        </div>
      </div>
    </div>
  );
}

function NotificationRow({
  item,
  isUnread,
  onSelect,
}: {
  item: NotificationItem;
  isUnread: boolean;
  onSelect: (item: NotificationItem) => void;
}) {
  const [imageFailed, setImageFailed] = useState(false);

  return (
    <li>
      <button
        type="button"
        onClick={() => onSelect(item)}
        className={cn(
          'group relative flex w-full items-start rounded-lg px-2.5 py-2.5 pl-4 text-left transition-colors focus:outline-none focus-visible:ring-2 focus-visible:ring-emerald-500/50',
          isUnread
            ? 'bg-emerald-500/[0.06] hover:bg-emerald-500/[0.1]'
            : 'hover:bg-white/[0.04]'
        )}
      >
        {isUnread && (
          <span
            aria-hidden="true"
            className="absolute left-1.5 top-1/2 h-1.5 w-1.5 -translate-y-1/2 rounded-full bg-emerald-400"
          />
        )}
        {item.tipo === 'match' ? (
          <MatchNotificationContent item={item} />
        ) : (
          <NewsNotificationContent
            item={item}
            imageFailed={imageFailed}
            onImageError={() => setImageFailed(true)}
          />
        )}
      </button>
    </li>
  );
}

export function NotificationsBell() {
  const { user, isAuthenticated } = useAuth();
  const userId = isAuthenticated && user ? user.id_usuario : null;

  // La key remonta el estado (lecturas, datos, timers) al cambiar de usuario.
  return <NotificationsBellInner key={userId ?? 'guest'} userId={userId} />;
}

function NotificationsBellInner({ userId }: { userId: number | null }) {
  const router = useRouter();
  const pathname = usePathname();
  const { lastLiveMessage, liveMessageSeq } = useWS();

  const [open, setOpen] = useState(false);
  const [data, setData] = useState<NotificationsResponse | null>(null);
  const [loading, setLoading] = useState(userId !== null);
  const [refreshing, setRefreshing] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [activeTab, setActiveTab] = useState<NotificationTab>('all');
  const [readIds, setReadIds] = useState<Set<string>>(() =>
    userId !== null && typeof window !== 'undefined'
      ? loadReadIds(userId)
      : new Set<string>()
  );

  const containerRef = useRef<HTMLDivElement>(null);
  const triggerRef = useRef<HTMLButtonElement>(null);
  const dataRef = useRef<NotificationsResponse | null>(null);
  const readIdsRef = useRef(readIds);
  const requestSeqRef = useRef(0);
  const lastFetchAtRef = useRef(0);
  const lastProcessedWsSeqRef = useRef(liveMessageSeq);

  const isAuthenticated = userId !== null;

  const loadNotifications = useCallback(async () => {
    if (userId === null) return;
    lastFetchAtRef.current = Date.now();
    const requestId = ++requestSeqRef.current;
    try {
      const response = await api.getNotifications({ limit: NOTIFICATIONS_LIMIT });
      if (requestId !== requestSeqRef.current) return;
      dataRef.current = response;
      setData(response);
      setError(null);
    } catch (err) {
      if (requestId !== requestSeqRef.current) return;
      setError(
        err instanceof Error ? err.message : 'No se pudieron cargar las notificaciones'
      );
    } finally {
      if (requestId === requestSeqRef.current) {
        setLoading(false);
      }
    }
  }, [userId]);

  // Carga inicial al montar con sesión activa.
  useEffect(() => {
    if (userId === null) return;
    queueMicrotask(() => {
      void loadNotifications();
    });
  }, [userId, loadNotifications]);

  // Polling cada 60 s solo con la pestaña visible.
  useEffect(() => {
    if (userId === null) return;
    const intervalId = window.setInterval(() => {
      if (document.visibilityState === 'visible') {
        void loadNotifications();
      }
    }, POLL_INTERVAL_MS);

    const handleVisibilityChange = () => {
      if (
        document.visibilityState === 'visible' &&
        Date.now() - lastFetchAtRef.current > OPEN_REFRESH_THRESHOLD_MS
      ) {
        void loadNotifications();
      }
    };
    document.addEventListener('visibilitychange', handleVisibilityChange);

    return () => {
      window.clearInterval(intervalId);
      document.removeEventListener('visibilitychange', handleVisibilityChange);
    };
  }, [userId, loadNotifications]);

  // Tiempo real: reutiliza el socket global /ws/live y refresca ante
  // actualizaciones, goles o cambios de estado de partidos favoritos.
  useEffect(() => {
    if (
      userId === null ||
      !lastLiveMessage ||
      liveMessageSeq <= lastProcessedWsSeqRef.current
    ) {
      return;
    }
    lastProcessedWsSeqRef.current = liveMessageSeq;
    if (mensajeAfectaFavorito(lastLiveMessage, dataRef.current)) {
      void loadNotifications();
    }
  }, [userId, lastLiveMessage, liveMessageSeq, loadNotifications]);

  // Cierre del panel con clic fuera o Escape.
  useEffect(() => {
    if (!open) return;
    const handlePointerDown = (event: MouseEvent) => {
      if (
        containerRef.current &&
        !containerRef.current.contains(event.target as Node)
      ) {
        setOpen(false);
      }
    };
    const handleKeyDown = (event: KeyboardEvent) => {
      if (event.key === 'Escape') {
        setOpen(false);
        triggerRef.current?.focus();
      }
    };
    document.addEventListener('mousedown', handlePointerDown);
    document.addEventListener('keydown', handleKeyDown);
    return () => {
      document.removeEventListener('mousedown', handlePointerDown);
      document.removeEventListener('keydown', handleKeyDown);
    };
  }, [open]);

  const markKeysRead = useCallback(
    (keys: string[]) => {
      if (userId === null || keys.length === 0) return;
      const next = new Set(readIdsRef.current);
      let changed = false;
      for (const key of keys) {
        if (!next.has(key)) {
          next.add(key);
          changed = true;
        }
      }
      if (!changed) return;
      const trimmed =
        next.size > MAX_READ_IDS
          ? new Set(Array.from(next).slice(-MAX_READ_IDS))
          : next;
      readIdsRef.current = trimmed;
      setReadIds(trimmed);
      persistReadIds(userId, trimmed);
    },
    [userId]
  );

  const handleRefresh = async () => {
    if (userId === null || refreshing) return;
    setRefreshing(true);
    try {
      await loadNotifications();
    } finally {
      setRefreshing(false);
    }
  };

  const handleToggle = () => {
    const next = !open;
    setOpen(next);
    if (
      next &&
      userId !== null &&
      Date.now() - lastFetchAtRef.current > OPEN_REFRESH_THRESHOLD_MS
    ) {
      void loadNotifications();
    }
  };

  const handleMarkAllRead = () => {
    if (!data) return;
    markKeysRead(data.items.map(getNotificationReadKey));
  };

  const handleItemClick = useCallback(
    (item: NotificationItem) => {
      markKeysRead([getNotificationReadKey(item)]);
      if (item.tipo === 'news' || item.es_externo) {
        window.open(item.url_destino, '_blank', 'noopener,noreferrer');
        return;
      }
      setOpen(false);
      router.push(item.url_destino);
    },
    [markKeysRead, router]
  );

  const items = data?.items ?? [];
  const unreadItems = items.filter((item) => !readIds.has(getNotificationReadKey(item)));
  const unreadCount = unreadItems.length;
  const hasUnreadLive = unreadItems.some(
    (item) => item.es_en_vivo || item.categoria === 'live'
  );
  const showBadge = isAuthenticated && unreadCount > 0;
  const badgeText = unreadCount > 9 ? '9+' : String(unreadCount);
  const matchCount = items.filter((item) => item.tipo === 'match').length;
  const newsCount = items.length - matchCount;
  const visibleItems =
    activeTab === 'all'
      ? items
      : items.filter((item) => item.tipo === activeTab);
  const counterLabel = data
    ? unreadCount > 0
      ? `${unreadCount} sin leer`
      : `${data.total} en total`
    : '';

  const renderEstado = () => {
    if (!isAuthenticated) {
      return (
        <div className="px-5 py-8 text-center">
          <div className="mx-auto flex h-10 w-10 items-center justify-center rounded-full border border-emerald-500/20 bg-emerald-500/10 text-emerald-300">
            <Bell className="h-4 w-4" aria-hidden="true" />
          </div>
          <p className="mx-auto mt-3 max-w-[270px] text-xs leading-relaxed text-slate-400">
            Iniciá sesión y elegí tus equipos favoritos para recibir alertas de partidos y
            noticias.
          </p>
          <Link
            href={`/login?next=${encodeURIComponent(pathname)}`}
            onClick={() => setOpen(false)}
            className="mt-4 inline-flex h-8 items-center justify-center rounded-lg bg-emerald-600 px-3 text-xs font-medium text-white transition-colors hover:bg-emerald-500 focus:outline-none focus:ring-2 focus:ring-emerald-500 focus:ring-offset-2 focus:ring-offset-slate-950"
          >
            Iniciar sesión
          </Link>
        </div>
      );
    }

    if (loading && !data) {
      return (
        <div className="flex items-center justify-center gap-2 px-4 py-8 text-xs text-slate-400">
          <Loader2 className="h-4 w-4 animate-spin text-emerald-400" aria-hidden="true" />
          <span>Cargando notificaciones...</span>
        </div>
      );
    }

    if (error && !data) {
      return (
        <div className="px-5 py-8 text-center">
          <p className="text-xs leading-relaxed text-slate-400">
            No pudimos cargar tus notificaciones. Revisá tu conexión e intentá de nuevo.
          </p>
          <Button
            type="button"
            variant="secondary"
            size="sm"
            className="mt-4"
            onClick={() => {
              void handleRefresh();
            }}
            isLoading={refreshing}
          >
            Reintentar
          </Button>
        </div>
      );
    }

    if (data && data.favoritos_count === 0) {
      return (
        <div className="px-5 py-8 text-center">
          <p className="text-xs leading-relaxed text-slate-400">
            Todavía no tenés equipos favoritos.
          </p>
          <Link
            href="/my-teams"
            onClick={() => setOpen(false)}
            className="mt-4 inline-flex h-8 items-center justify-center rounded-lg border border-emerald-500/30 bg-emerald-500/10 px-3 text-xs font-medium text-emerald-300 transition-colors hover:bg-emerald-500/15 focus:outline-none focus:ring-2 focus:ring-emerald-500 focus:ring-offset-2 focus:ring-offset-slate-950"
          >
            Mis Equipos
          </Link>
        </div>
      );
    }

    if (data && data.items.length === 0) {
      return (
        <div className="px-5 py-8 text-center">
          <p className="mx-auto max-w-[270px] text-xs leading-relaxed text-slate-400">
            No hay partidos ni noticias recientes para tus equipos favoritos.
          </p>
          <Button
            type="button"
            variant="secondary"
            size="sm"
            className="mt-4"
            onClick={() => {
              void handleRefresh();
            }}
            isLoading={refreshing}
          >
            Actualizar
          </Button>
        </div>
      );
    }

    if (data && visibleItems.length === 0) {
      return (
        <div className="px-5 py-8 text-center">
          <p className="text-xs leading-relaxed text-slate-400">
            No hay novedades en esta pestaña.
          </p>
          <Button
            type="button"
            variant="secondary"
            size="sm"
            className="mt-4"
            onClick={() => {
              void handleRefresh();
            }}
            isLoading={refreshing}
          >
            Actualizar
          </Button>
        </div>
      );
    }

    return (
      <>
        {error && (
          <div className="mx-3 mb-2 flex items-center justify-between gap-2 rounded-lg border border-red-500/20 bg-red-500/10 px-2.5 py-2 text-[11px] text-red-200">
            <span className="truncate">No se pudo actualizar.</span>
            <button
              type="button"
              onClick={() => {
                void handleRefresh();
              }}
              className="shrink-0 font-medium text-red-100 underline decoration-red-300/50 underline-offset-2 hover:text-white"
            >
              Reintentar
            </button>
          </div>
        )}
        <ul className="space-y-1 p-1.5">
          {visibleItems.map((item) => (
            <NotificationRow
              key={item.id}
              item={item}
              isUnread={!readIds.has(getNotificationReadKey(item))}
              onSelect={handleItemClick}
            />
          ))}
        </ul>
      </>
    );
  };

  const tabs: Array<{ id: NotificationTab; label: string; count: number }> = [
    { id: 'all', label: 'Todas', count: items.length },
    { id: 'match', label: 'Partidos', count: matchCount },
    { id: 'news', label: 'Noticias', count: newsCount },
  ];

  return (
    <div ref={containerRef} className="relative">
      <Button
        ref={triggerRef}
        type="button"
        variant="ghost"
        size="icon"
        className="group relative rounded-lg border border-slate-800/80 bg-slate-900/60 hover:border-slate-700 hover:bg-slate-800/80"
        onClick={handleToggle}
        aria-label={
          showBadge ? `Notificaciones, ${unreadCount} sin leer` : 'Notificaciones'
        }
        aria-haspopup="dialog"
        aria-expanded={open}
        aria-controls="notifications-panel"
      >
        <Bell className="h-5 w-5 text-slate-400 transition-colors group-hover:text-white" />
        {showBadge && (
          <span
            className={cn(
              'absolute -right-0.5 -top-0.5 flex h-4 min-w-4 items-center justify-center rounded-full px-1 text-[10px] font-bold leading-none tabular-nums text-white ring-2 ring-slate-950',
              hasUnreadLive ? 'bg-red-500' : 'bg-emerald-500'
            )}
          >
            {badgeText}
          </span>
        )}
      </Button>

      {open && (
        <div
          id="notifications-panel"
          role="dialog"
          aria-label="Notificaciones"
          className="absolute right-0 top-full z-50 mt-2 max-h-[460px] w-[380px] max-w-[calc(100vw-2rem)] overflow-y-auto rounded-xl border border-slate-800 bg-slate-900/95 shadow-2xl shadow-black/50 backdrop-blur-md"
        >
          <div className="sticky top-0 z-10 border-b border-slate-800 bg-slate-900/95 px-3.5 py-3 backdrop-blur-md">
            <div className="flex items-center justify-between gap-2">
              <div className="flex min-w-0 items-baseline gap-2">
                <h2 className="text-sm font-semibold tracking-wide text-white">
                  Notificaciones
                </h2>
                {isAuthenticated && data && (
                  <span className="truncate text-[10px] text-slate-500 tabular-nums">
                    {counterLabel}
                  </span>
                )}
              </div>
              {isAuthenticated && (
                <Button
                  type="button"
                  variant="ghost"
                  size="sm"
                  className="h-7 shrink-0 gap-1 px-2 py-1 text-[11px]"
                  onClick={() => {
                    void handleRefresh();
                  }}
                  disabled={refreshing || loading}
                  aria-label="Actualizar notificaciones"
                >
                  <RefreshCw
                    className={cn('h-3 w-3', (refreshing || loading) && 'animate-spin')}
                    aria-hidden="true"
                  />
                  <span>Actualizar</span>
                </Button>
              )}
            </div>

            {isAuthenticated && data && (
              <div className="mt-2 flex flex-wrap items-center justify-between gap-2">
                <div
                  className="flex items-center gap-1"
                  role="tablist"
                  aria-label="Filtrar notificaciones"
                >
                  {tabs.map((tab) => {
                    const active = activeTab === tab.id;
                    return (
                      <button
                        key={tab.id}
                        type="button"
                        role="tab"
                        aria-selected={active}
                        onClick={() => setActiveTab(tab.id)}
                        className={cn(
                          'inline-flex items-center gap-1 rounded-full border px-2 py-1 text-[11px] font-medium transition-colors focus:outline-none focus-visible:ring-2 focus-visible:ring-emerald-500/50',
                          active
                            ? 'border-emerald-500/30 bg-emerald-500/15 text-emerald-300'
                            : 'border-white/5 bg-white/[0.03] text-slate-400 hover:border-white/10 hover:bg-white/[0.06] hover:text-slate-200'
                        )}
                      >
                        <span>{tab.label}</span>
                        <span
                          className={cn(
                            'text-[10px] tabular-nums',
                            active ? 'text-emerald-400/80' : 'text-slate-500'
                          )}
                        >
                          {tab.count}
                        </span>
                      </button>
                    );
                  })}
                </div>

                <Button
                  type="button"
                  variant="ghost"
                  size="sm"
                  className="h-7 gap-1 px-2 py-1 text-[11px]"
                  onClick={handleMarkAllRead}
                  disabled={unreadCount === 0}
                >
                  <CheckCheck className="h-3 w-3" aria-hidden="true" />
                  <span>Marcar todas como leídas</span>
                </Button>
              </div>
            )}
          </div>

          {renderEstado()}
        </div>
      )}
    </div>
  );
}
