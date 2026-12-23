import type {
  BackendStatsUpdate,
  BackendTeamStats,
  MatchDetailResponse,
  MatchStatistic,
} from '@/lib/types';

export type StatsSide = 'local' | 'visitante';
export type RawStatsPair = Record<StatsSide, BackendTeamStats>;
export type StatKey = keyof BackendTeamStats;
export type EditableStatKey = Exclude<StatKey, 'precision_pases'>;

interface StatDefinition {
  key: StatKey;
  label: string;
  section: string;
  percentage: boolean;
  negative?: boolean;
}

/** Mismo orden, etiquetas y secciones que MatchDetailService._STAT_LABELS / _SECCIONES. */
export const STAT_DEFINITIONS: StatDefinition[] = [
  { key: 'posesion', label: 'Posesión', section: 'Juego y posesión', percentage: true },
  { key: 'remates_totales', label: 'Tiros totales', section: 'Ataque', percentage: false },
  { key: 'remates_al_arco', label: 'Tiros al arco', section: 'Ataque', percentage: false },
  { key: 'corners', label: 'Córners', section: 'Ataque', percentage: false },
  { key: 'faltas', label: 'Faltas', section: 'Defensa y disciplina', percentage: false, negative: true },
  { key: 'offsides', label: 'Fueras de juego', section: 'Defensa y disciplina', percentage: false, negative: true },
  { key: 'tarjetas_amarillas', label: 'Tarjetas amarillas', section: 'Defensa y disciplina', percentage: false, negative: true },
  { key: 'tarjetas_rojas', label: 'Tarjetas rojas', section: 'Defensa y disciplina', percentage: false, negative: true },
  { key: 'atajadas', label: 'Atajadas', section: 'Defensa y disciplina', percentage: false },
  { key: 'pases', label: 'Pases', section: 'Pases', percentage: false },
  { key: 'pases_precisos', label: 'Pases precisos', section: 'Pases', percentage: false },
  { key: 'precision_pases', label: 'Precisión de pases', section: 'Pases', percentage: true },
];

export const EDITABLE_STAT_KEYS: EditableStatKey[] = STAT_DEFINITIONS.filter(
  (def) => def.key !== 'precision_pases'
).map((def) => def.key as EditableStatKey);

export const STAT_SECTIONS: { title: string; keys: StatKey[] }[] = [
  { title: 'Juego y posesión', keys: ['posesion'] },
  { title: 'Ataque', keys: ['remates_totales', 'remates_al_arco', 'corners'] },
  {
    title: 'Defensa y disciplina',
    keys: ['faltas', 'offsides', 'tarjetas_amarillas', 'tarjetas_rojas', 'atajadas'],
  },
  { title: 'Pases', keys: ['pases', 'pases_precisos', 'precision_pases'] },
];

export function getStatLabel(key: StatKey): string {
  return STAT_DEFINITIONS.find((def) => def.key === key)?.label ?? key;
}

export function isEditableStatKey(key: StatKey): key is EditableStatKey {
  return key !== 'precision_pases';
}

export function isPercentageStat(key: StatKey): boolean {
  return key === 'posesion' || key === 'precision_pases';
}

export function computePassAccuracy(pases: number, pasesPrecisos: number): number {
  const total = Number(pases);
  const precisos = Number(pasesPrecisos);
  if (!Number.isFinite(total) || total <= 0 || !Number.isFinite(precisos)) return 0;
  return Math.round((precisos / total) * 1000) / 10;
}

function clampPossession(value: number): number {
  if (!Number.isFinite(value)) return 50;
  return Math.round(Math.min(100, Math.max(0, value)) * 10) / 10;
}

function toNonNegativeInt(value: unknown): number {
  const numeric = Number(value);
  if (!Number.isFinite(numeric) || numeric < 0) return 0;
  return Math.floor(numeric);
}

export function normalizeTeamStats(
  raw: Partial<BackendTeamStats> | null | undefined,
  defaultPossession = 50
): BackendTeamStats {
  const stats: BackendTeamStats = {
    posesion: clampPossession(Number(raw?.posesion ?? defaultPossession)),
    remates_totales: toNonNegativeInt(raw?.remates_totales),
    remates_al_arco: toNonNegativeInt(raw?.remates_al_arco),
    corners: toNonNegativeInt(raw?.corners),
    faltas: toNonNegativeInt(raw?.faltas),
    offsides: toNonNegativeInt(raw?.offsides),
    tarjetas_amarillas: toNonNegativeInt(raw?.tarjetas_amarillas),
    tarjetas_rojas: toNonNegativeInt(raw?.tarjetas_rojas),
    atajadas: toNonNegativeInt(raw?.atajadas),
    pases: toNonNegativeInt(raw?.pases),
    pases_precisos: toNonNegativeInt(raw?.pases_precisos),
    precision_pases: 0,
  };
  if (stats.remates_al_arco > stats.remates_totales) {
    stats.remates_al_arco = stats.remates_totales;
  }
  if (stats.pases_precisos > stats.pases) {
    stats.pases_precisos = stats.pases;
  }
  stats.precision_pases = computePassAccuracy(stats.pases, stats.pases_precisos);
  return stats;
}

export function emptyStatsPair(): RawStatsPair {
  return {
    local: normalizeTeamStats(undefined, 50),
    visitante: normalizeTeamStats(undefined, 50),
  };
}

export function normalizeStatsPair(
  raw: Partial<Record<StatsSide, Partial<BackendTeamStats> | null | undefined>> | null | undefined
): RawStatsPair | null {
  if (!raw || typeof raw !== 'object') return null;
  if (!raw.local && !raw.visitante) return null;
  const local = normalizeTeamStats(raw.local, 50);
  const visitante = normalizeTeamStats(raw.visitante, 50);
  if (Math.abs(local.posesion + visitante.posesion - 100) > 0.05) {
    visitante.posesion = Math.round((100 - local.posesion) * 10) / 10;
  }
  return { local, visitante };
}

export function extractRawStatsFromDetail(detail: MatchDetailResponse | null | undefined): RawStatsPair | null {
  const detalles = detail?.detalles_avanzados;
  if (!detail || !detalles || typeof detalles !== 'object') return null;
  const statsMap = (detalles as Record<string, unknown>).estadisticas;
  if (!statsMap || typeof statsMap !== 'object') return null;

  const idLocal = detail.juega?.find((j) => j.tipo === 'local')?.id_equipo;
  const idVisitante = detail.juega?.find((j) => j.tipo === 'visitante')?.id_equipo;
  const read = (id: number | undefined) => {
    if (id == null) return undefined;
    const map = statsMap as Record<string, unknown>;
    return (map[String(id)] ?? map[id as unknown as string]) as Partial<BackendTeamStats> | undefined;
  };
  const rawLocal = read(idLocal);
  const rawVisitante = read(idVisitante);
  if (!rawLocal && !rawVisitante) return null;
  return normalizeStatsPair({ local: rawLocal, visitante: rawVisitante });
}

export function applyCoherence(team: BackendTeamStats): BackendTeamStats {
  const next = { ...team };
  next.pases = toNonNegativeInt(next.pases);
  next.pases_precisos = Math.min(toNonNegativeInt(next.pases_precisos), next.pases);
  next.remates_totales = toNonNegativeInt(next.remates_totales);
  next.remates_al_arco = Math.min(toNonNegativeInt(next.remates_al_arco), next.remates_totales);
  next.precision_pases = computePassAccuracy(next.pases, next.pases_precisos);
  return next;
}

export function rawStatsEqual(a: RawStatsPair, b: RawStatsPair): boolean {
  return (['local', 'visitante'] as const).every((side) =>
    STAT_DEFINITIONS.every((def) => a[side][def.key] === b[side][def.key])
  );
}

/** Aplica un cambio de métrica manteniendo coherencia y posesión total = 100. */
export function updateStatValue(
  pair: RawStatsPair,
  side: StatsSide,
  key: EditableStatKey,
  value: number
): RawStatsPair {
  const next: RawStatsPair = {
    local: { ...pair.local },
    visitante: { ...pair.visitante },
  };
  const team = next[side];
  if (key === 'posesion') {
    const posesion = clampPossession(value);
    team.posesion = posesion;
    const other: StatsSide = side === 'local' ? 'visitante' : 'local';
    next[other].posesion = Math.round((100 - posesion) * 10) / 10;
    return next;
  }

  let numeric = Math.max(0, Math.round(Number.isFinite(value) ? value : 0));
  if (key === 'remates_al_arco') numeric = Math.min(numeric, team.remates_totales);
  if (key === 'pases_precisos') numeric = Math.min(numeric, team.pases);
  team[key] = numeric;
  if (key === 'remates_totales' && team.remates_al_arco > numeric) {
    team.remates_al_arco = numeric;
  }
  if (key === 'pases' && team.pases_precisos > numeric) {
    team.pases_precisos = numeric;
  }
  team.precision_pases = computePassAccuracy(team.pases, team.pases_precisos);
  return next;
}

export function buildStatsPatch(prev: RawStatsPair, next: RawStatsPair): BackendStatsUpdate {
  const patch: BackendStatsUpdate = {};
  for (const side of ['local', 'visitante'] as const) {
    const sidePatch: Partial<BackendTeamStats> = {};
    for (const key of EDITABLE_STAT_KEYS) {
      if (prev[side][key] !== next[side][key]) {
        (sidePatch as Record<string, number>)[key] = next[side][key];
      }
    }
    if (Object.keys(sidePatch).length > 0) patch[side] = sidePatch;
  }
  return patch;
}

function formatValue(value: number, percentage: boolean): string {
  if (percentage) return `${value.toFixed(1)}%`;
  const numeric = Number(value);
  return Number.isInteger(numeric) ? String(numeric) : String(numeric);
}

/** Réplica local de MatchDetailService._map_estadisticas para updates optimistas sin flicker. */
export function buildEstadisticasFromRaw(pair: RawStatsPair): MatchStatistic[] {
  return STAT_DEFINITIONS.map((def) => {
    const localValue = pair.local[def.key] ?? 0;
    const visitanteValue = pair.visitante[def.key] ?? 0;
    let destacarLocal = false;
    let destacarVisita = false;
    if (!def.negative) {
      if (localValue > visitanteValue) destacarLocal = true;
      else if (visitanteValue > localValue) destacarVisita = true;
    }
    return {
      nombre: def.label,
      seccion: def.section,
      valor_local: localValue,
      valor_visitante: visitanteValue,
      formato: def.percentage ? 'porcentaje' : 'numero',
      valor_local_display: formatValue(localValue, def.percentage),
      valor_visitante_display: formatValue(visitanteValue, def.percentage),
      destacar_local: destacarLocal,
      destacar_visita: destacarVisita,
    };
  });
}
