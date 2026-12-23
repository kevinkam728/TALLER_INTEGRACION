import { clsx, type ClassValue } from 'clsx';
import { twMerge } from 'tailwind-merge';
import { format, formatDistanceToNow, parseISO } from 'date-fns';
import { es } from 'date-fns/locale';

export function cn(...inputs: ClassValue[]) {
  return twMerge(clsx(inputs));
}

export function formatDate(dateString: string, pattern = 'dd/MM/yyyy'): string {
  try {
    return format(parseISO(dateString), pattern, { locale: es });
  } catch {
    return dateString;
  }
}

export function formatDateTime(dateString: string): string {
  return formatDate(dateString, 'dd/MM/yyyy HH:mm');
}

export function formatTime(dateString: string): string {
  return formatDate(dateString, 'HH:mm');
}

export function formatRelativeTime(dateString: string): string {
  try {
    return formatDistanceToNow(parseISO(dateString), { addSuffix: true, locale: es });
  } catch {
    return dateString;
  }
}

// Backend estado values: 'programado', 'en_juego', 'medio_tiempo', 'finalizado', 'postergado', 'cancelado'
export function getMatchStatusLabel(status: string): { label: string; className: string } {
  const statusMap: Record<string, { label: string; className: string }> = {
    programado: { label: 'Programado', className: 'bg-slate-700 text-slate-300' },
    en_juego: { label: 'EN VIVO', className: 'bg-emerald-500/20 text-emerald-400 animate-pulse' },
    medio_tiempo: { label: 'Medio Tiempo', className: 'bg-amber-500/20 text-amber-400' },
    finalizado: { label: 'Finalizado', className: 'bg-slate-700 text-slate-400' },
    postergado: { label: 'Pospuesto', className: 'bg-amber-500/20 text-amber-400' },
    cancelado: { label: 'Cancelado', className: 'bg-red-500/20 text-red-400' },
  };
  return statusMap[status] || { label: status, className: 'bg-slate-700 text-slate-300' };
}

export function getEventIcon(type: string) {
  const icons: Record<string, string> = {
    gol: '⚽',
    penal: '🎯',
    en_contra: '🚫',
    tarjeta_amarilla: '🟨',
    tarjeta_roja: '🟥',
    cambio: '🔄',
    var: '📺',
  };
  return icons[type.toLowerCase()] || '📌';
}

export function getEventLabel(type: string): string {
  const labels: Record<string, string> = {
    gol: 'Gol',
    penal: 'Penal',
    en_contra: 'En Contra',
    tarjeta_amarilla: 'Tarjeta Amarilla',
    tarjeta_roja: 'Tarjeta Roja',
    cambio: 'Cambio',
    var: 'VAR',
  };
  return labels[type.toLowerCase()] || type;
}

export function getEventColor(type: string): string {
  const colors: Record<string, string> = {
    gol: 'text-emerald-400',
    penal: 'text-emerald-400',
    en_contra: 'text-red-400',
    tarjeta_amarilla: 'text-amber-400',
    tarjeta_roja: 'text-red-400',
    cambio: 'text-blue-400',
    var: 'text-purple-400',
  };
  return colors[type.toLowerCase()] || 'text-slate-400';
}

export function formatProbability(value: number): string {
  return `${(value * 100).toFixed(1)}%`;
}

export function formatElo(rating: number | null): string {
  if (rating === null || rating === undefined) return '—';
  return rating.toLocaleString();
}

export function truncate(str: string, length: number): string {
  if (str.length <= length) return str;
  return `${str.slice(0, length)}...`;
}

export function generateId(): string {
  return Math.random().toString(36).substring(2, 15);
}

export function debounce<T extends (...args: unknown[]) => unknown>(
  fn: T,
  ms: number
): (...args: Parameters<T>) => void {
  let timeoutId: ReturnType<typeof setTimeout>;
  return (...args: Parameters<T>) => {
    clearTimeout(timeoutId);
    timeoutId = setTimeout(() => fn(...args), ms);
  };
}

export function throttle<T extends (...args: unknown[]) => unknown>(
  fn: T,
  ms: number
): (...args: Parameters<T>) => void {
  let lastCall = 0;
  return (...args: Parameters<T>) => {
    const now = Date.now();
    if (now - lastCall >= ms) {
      lastCall = now;
      fn(...args);
    }
  };
}

export type JuegaTeamItem = {
  tipo: 'local' | 'visitante';
  equipo?: {
    id_equipo?: number;
    espn_id?: string;
    nombre?: string;
    escudo_url?: string | null;
    pais?: string;
  } | null;
};

// Helper to extract local/visitante teams from juega array (defensivo: nunca lanza si juega es undefined)
export function getTeamsFromJuega(juega?: JuegaTeamItem[] | null) {
  const list = Array.isArray(juega) ? juega : [];
  const local = list.find(j => j?.tipo === 'local')?.equipo ?? undefined;
  const visitante = list.find(j => j?.tipo === 'visitante')?.equipo ?? undefined;
  return { local, visitante };
}

// Helper to get team name from juega
export function getTeamName(juega?: JuegaTeamItem[] | null, tipo: 'local' | 'visitante' = 'local'): string {
  const list = Array.isArray(juega) ? juega : [];
  return list.find(j => j?.tipo === tipo)?.equipo?.nombre || 'Equipo';
}

// Helper to get team escudo from juega
export function getTeamEscudo(juega?: JuegaTeamItem[] | null, tipo: 'local' | 'visitante' = 'local'): string | null {
  const list = Array.isArray(juega) ? juega : [];
  return list.find(j => j?.tipo === tipo)?.equipo?.escudo_url || null;
}