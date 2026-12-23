import type { EventResponse, JuegaResponse } from '@/lib/types';

export type EventSide = 'local' | 'visitante' | 'neutral';

export type CanonicalEventType =
  | 'gol'
  | 'penal'
  | 'penal_fallado'
  | 'en_contra'
  | 'tarjeta_amarilla'
  | 'tarjeta_roja'
  | 'doble_amarilla'
  | 'cambio'
  | 'var'
  | 'inicio'
  | 'entretiempo'
  | 'final'
  | 'otro';

export interface NormalizedTimelineEvent {
  key: string;
  nroEvento: number;
  minuto: number;
  minuteLabel: string;
  side: EventSide;
  type: CanonicalEventType;
  title: string;
  detail: string;
  fullText: string;
  teamName?: string;
  teamShort?: string;
}

const NEUTRAL_TYPES: ReadonlySet<CanonicalEventType> = new Set([
  'inicio',
  'entretiempo',
  'final',
]);

function normalizeText(value: string): string {
  return value
    .normalize('NFD')
    .replace(/[\u0300-\u036f]/g, '')
    .toLowerCase()
    .replace(/\s+/g, ' ')
    .trim();
}

function classifyEventType(raw: string): CanonicalEventType {
  const text = normalizeText(raw).replace(/_/g, ' ');
  if (!text) return 'otro';
  const has = (needle: string) => text.includes(needle);

  if (has('own goal') || has('gol en contra') || has('en contra')) return 'en_contra';
  if (
    has('penalty - missed') ||
    has('penalty missed') ||
    has('missed penalty') ||
    has('penal fallado') ||
    has('penalti fallado')
  ) {
    return 'penal_fallado';
  }
  if (
    has('second yellow') ||
    has('yellow red') ||
    has('yellow-red') ||
    has('doble amarilla') ||
    has('segunda amarilla')
  ) {
    return 'doble_amarilla';
  }
  if (has('yellow card') || has('tarjeta amarilla') || text === 'amarilla') {
    return 'tarjeta_amarilla';
  }
  if (has('red card') || has('tarjeta roja') || text === 'roja') return 'tarjeta_roja';
  if (has('substitution') || has('sustitucion') || has('cambio')) return 'cambio';
  if (text === 'var' || has(' var') || has('var ') || has('video assistant')) return 'var';
  if (has('kickoff') || has('kick off') || has('inicio') || has('start of match')) {
    return 'inicio';
  }
  if (
    has('halftime') ||
    has('half time') ||
    has('half-time') ||
    has('entretiempo') ||
    has('medio tiempo') ||
    has('end of first half')
  ) {
    return 'entretiempo';
  }
  if (
    has('full time') ||
    has('full-time') ||
    has('fulltime') ||
    has('final del partido') ||
    has('end of match') ||
    has('match end') ||
    has('final whistle') ||
    text === 'final'
  ) {
    return 'final';
  }
  if (has('penalty') || has('penal')) return 'penal';
  if (has('goal') || has('gol')) return 'gol';
  return 'otro';
}

function resolveEventType(eventType: string, description: string): CanonicalEventType {
  const fromType = classifyEventType(eventType);
  if (fromType !== 'otro') return fromType;
  return classifyEventType(description);
}

function getEventDetail(type: CanonicalEventType, rawText: string): string {
  const text = normalizeText(rawText);
  switch (type) {
    case 'gol':
      if (text.includes('header') || text.includes('cabeza')) return 'Gol de cabeza';
      if (
        text.includes('free-kick') ||
        text.includes('free kick') ||
        text.includes('tiro libre')
      ) {
        return 'Gol de tiro libre';
      }
      if (text.includes('penalty') || text.includes('penal')) return 'Gol de penal';
      return 'Gol';
    case 'penal':
      return 'Gol de penal';
    case 'penal_fallado':
      return 'Penal fallado';
    case 'en_contra':
      return 'Gol en contra';
    case 'tarjeta_amarilla':
      return 'Amarilla';
    case 'tarjeta_roja':
      return 'Roja';
    case 'doble_amarilla':
      return 'Doble amarilla';
    case 'cambio':
      return 'Cambio';
    case 'var':
      return 'VAR';
    case 'inicio':
      return 'Inicio del partido';
    case 'entretiempo':
      return 'Entretiempo';
    case 'final':
      return 'Final del partido';
    default:
      return '';
  }
}

function buildTeamIndex(juega: JuegaResponse[] | null | undefined) {
  const list = Array.isArray(juega) ? juega : [];
  const local = list.find((j) => j.tipo === 'local')?.equipo;
  const visitante = list.find((j) => j.tipo === 'visitante')?.equipo;
  const byName = new Map<string, EventSide>();

  if (local?.nombre) byName.set(normalizeText(local.nombre), 'local');
  if (visitante?.nombre) byName.set(normalizeText(visitante.nombre), 'visitante');

  return { local, visitante, byName };
}

function shortTeamName(name?: string): string | undefined {
  if (!name) return undefined;
  const words = name.trim().split(/\s+/).filter(Boolean);
  if (words.length === 0) return undefined;
  if (words.length === 1) return words[0].slice(0, 3).toUpperCase();
  return words
    .slice(0, 3)
    .map((word) => word[0])
    .join('')
    .toUpperCase();
}

function inferSide(
  event: EventResponse,
  type: CanonicalEventType,
  description: string,
  teams: ReturnType<typeof buildTeamIndex>
): EventSide {
  if (NEUTRAL_TYPES.has(type)) return 'neutral';

  if (event.equipo_id != null) {
    if (event.equipo_id === teams.local?.id_equipo) return 'local';
    if (event.equipo_id === teams.visitante?.id_equipo) return 'visitante';
  }

  const descNorm = normalizeText(description);

  // El formato ESPN suele incluir al equipo entre paréntesis: "Jugador (Equipo) ...".
  for (const match of descNorm.matchAll(/\(([^)]+)\)/g)) {
    const parenthesized = match[1].trim();
    const side = teams.byName.get(parenthesized);
    if (side) return side;
  }

  const localName = teams.local?.nombre ? normalizeText(teams.local.nombre) : '';
  const visitanteName = teams.visitante?.nombre ? normalizeText(teams.visitante.nombre) : '';
  const mentionsLocal = Boolean(localName) && descNorm.includes(localName);
  const mentionsVisitante = Boolean(visitanteName) && descNorm.includes(visitanteName);
  if (mentionsVisitante && !mentionsLocal) return 'visitante';
  if (mentionsLocal && !mentionsVisitante) return 'local';

  const origen = normalizeText(event.origen);
  if (origen === 'visitante') return 'visitante';
  if (origen === 'neutral' || origen === 'neutro') return 'neutral';
  return 'local';
}

function getMinuteLabel(event: EventResponse, description: string): string {
  const plusWithQuote = description.match(/\b(\d+)\s*\+\s*(\d+)\s*'/);
  if (plusWithQuote) return `${plusWithQuote[1]}+${plusWithQuote[2]}'`;
  const plusAt = description.match(/\bat\s+(\d+)\s*\+\s*(\d+)\b/i);
  if (plusAt) return `${plusAt[1]}+${plusAt[2]}'`;
  return `${event.minuto}'`;
}

function escapeRegExp(value: string): string {
  return value.replace(/[.*+?^${}()|[\]\\]/g, '\\$&');
}

function removeTeamParentheticals(text: string, teams: ReturnType<typeof buildTeamIndex>): string {
  const teamNames = [teams.local?.nombre, teams.visitante?.nombre].filter(
    (name): name is string => Boolean(name)
  );

  let cleaned = text;
  for (const name of teamNames) {
    const escaped = escapeRegExp(name);
    cleaned = cleaned.replace(new RegExp(`\\(\\s*${escaped}\\s*\\)`, 'gi'), ' ');

    // También tolera variantes de acentos/espacios en el nombre entre paréntesis.
    const nameNorm = normalizeText(name);
    cleaned = cleaned.replace(/\(([^)]*)\)/g, (match, inner: string) => {
      return normalizeText(inner) === nameNorm ? ' ' : match;
    });
  }
  return cleaned;
}

const GENERIC_LABELS = new Set([
  'goal',
  'gol',
  'penalty',
  'penal',
  'own goal',
  'yellow card',
  'red card',
  'second yellow',
  'substitution',
  'cambio',
  'var',
  'kickoff',
  'halftime',
  'half time',
  'full time',
  'inicio',
  'entretiempo',
  'final',
]);

function cleanPlayerTitle(
  rawDescription: string,
  teams: ReturnType<typeof buildTeamIndex>
): string {
  let text = rawDescription.trim();
  if (!text) return '';

  text = text.replace(/\s+at\s+\d+(?:\s*\+\s*\d+)?'?\s*$/i, '');
  text = text.replace(/\s*\((?:min|minuto)\.?\s*\d+(?:\s*\+\s*\d+)?'?\)\s*$/i, '');
  text = text.replace(/\s+min(?:uto)?\.?\s+\d+(?:\s*\+\s*\d+)?'?\s*$/i, '');
  text = removeTeamParentheticals(text, teams);

  // Prefijos comunes antes de quitar etiquetas genéricas.
  const prefixes = [
    /^\s*(?:yellow card|red card|second yellow card)\s+(?:for|to|on|a|para)\s+/i,
    /^\s*(?:tarjeta amarilla|tarjeta roja|doble amarilla)\s+(?:para|a|de)\s+/i,
    /^\s*(?:goal|gol)\s+(?:by|for|de)\s+(?!(?:cabeza|tiro libre|penal)\b)/i,
    /^\s*(?:substitution|cambio)\s*(?:for|de|en|a|[-–—:])\s*/i,
  ];
  for (const pattern of prefixes) {
    text = text.replace(pattern, ' ');
  }

  // Etiquetas específicas de ESPN (en inglés) y sus equivalentes en español.
  const labelPatterns = [
    /goal\s*[-–—]\s*header/gi,
    /goal\s*[-–—]\s*free[\s-]*kick/gi,
    /goal\s*[-–—]\s*penalty/gi,
    /penalty\s*[-–—]\s*scored/gi,
    /penalty\s*[-–—]\s*missed/gi,
    /own\s+goal/gi,
    /second\s+yellow(?:\s+card)?/gi,
    /yellow\s*[-–—/]\s*red(?:\s+card)?/gi,
    /yellow\s+card/gi,
    /red\s+card/gi,
    /substitution/gi,
    /video\s+assistant\s+referee/gi,
    /\bVAR\b/gi,
    /\bkick[\s-]*off\b/gi,
    /\bhalf[\s-]*time\b/gi,
    /\bfull[\s-]*time\b/gi,
    /gol\s+en\s+contra/gi,
    /gol\s+de\s+cabeza/gi,
    /gol\s+de\s+tiro\s+libre/gi,
    /gol\s+de\s+penal/gi,
    /penal\s+fallado/gi,
    /tarjeta\s+amarilla/gi,
    /tarjeta\s+roja/gi,
    /doble\s+amarilla/gi,
    /\bcambio\b/gi,
    /\binicio\s+del\s+partido\b/gi,
    /\bfinal\s+del\s+partido\b/gi,
    /\b(?:goal|gol|penalty|penal)\b/gi,
  ];
  for (const pattern of labelPatterns) {
    text = text.replace(pattern, ' ');
  }

  text = text
    .replace(/^[\s\-–—:·|]+|[\s\-–—:·|]+$/g, '')
    .replace(/\s+/g, ' ')
    .trim();

  if (GENERIC_LABELS.has(normalizeText(text))) return '';
  return text;
}

export function normalizeTimelineEvents(
  eventos: EventResponse[] | null | undefined,
  juega: JuegaResponse[] | null | undefined
): NormalizedTimelineEvent[] {
  const teams = buildTeamIndex(juega);
  const list = Array.isArray(eventos) ? eventos : [];

  return list
    .slice()
    .sort((a, b) => a.minuto - b.minuto || a.nro_evento - b.nro_evento)
    .map((event, index) => {
      const description = event.descripcion ?? '';
      const type = resolveEventType(event.tipo, description);
      const side = inferSide(event, type, description, teams);
      const detailLabel = getEventDetail(type, `${event.tipo} ${description}`);
      const cleanedTitle = cleanPlayerTitle(description, teams);

      let title = cleanedTitle;
      let detail = detailLabel;
      if (NEUTRAL_TYPES.has(type)) {
        title = detailLabel || cleanedTitle || 'Evento';
        detail = '';
      } else if (!title) {
        title = detail || 'Evento';
        detail = '';
      } else if (detail && normalizeText(title) === normalizeText(detail)) {
        detail = '';
      }

      const teamName =
        side === 'local'
          ? teams.local?.nombre
          : side === 'visitante'
            ? teams.visitante?.nombre
            : undefined;
      const fullText = detail ? `${title} · ${detail}` : title;

      return {
        key: `${event.nro_evento}-${event.espn_event_key}-${index}`,
        nroEvento: event.nro_evento,
        minuto: event.minuto,
        minuteLabel: getMinuteLabel(event, description),
        side,
        type,
        title,
        detail,
        fullText,
        teamName,
        teamShort: shortTeamName(teamName),
      };
    });
}
