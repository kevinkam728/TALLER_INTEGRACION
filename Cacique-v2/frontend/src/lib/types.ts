import { z } from 'zod';

// ============================================
// COMMON / PAGINATION
// ============================================
export const PaginatedResponseSchema = z.object({
  total: z.number(),
  limit: z.number(),
  offset: z.number(),
});

export type PaginatedResponse<T> = z.infer<typeof PaginatedResponseSchema> & { data: T[] };

// ============================================
// MATCHES & LIVE
// ============================================
export const TeamBasicSchema = z.object({
  id_equipo: z.number(),
  espn_id: z.string(),
  nombre: z.string(),
  escudo_url: z.string().nullable(),
  pais: z.string(),
  estadio: z.string().nullable().optional(),
  director_tecnico: z.string().nullable().optional(),
});

export type TeamBasic = z.infer<typeof TeamBasicSchema>;

export const JuegaResponseSchema = z.object({
  id_equipo: z.number(),
  tipo: z.enum(['local', 'visitante']),
  equipo: TeamBasicSchema,
});

export type JuegaResponse = z.infer<typeof JuegaResponseSchema>;

export const EventResponseSchema = z.object({
  nro_evento: z.number(),
  espn_event_key: z.string(),
  tipo: z.string(),
  descripcion: z.string(),
  minuto: z.number(),
  origen: z.string(),
  fecha_registro: z.string(),
  equipo_id: z.number().optional(),
});

export type EventResponse = z.infer<typeof EventResponseSchema>;

export const HistorialResponseSchema = z.object({
  timestamp: z.string(),
  prob_local: z.number(),
  prob_visitante: z.number(),
  prob_empate: z.number(),
});

export type HistorialResponse = z.infer<typeof HistorialResponseSchema>;

export const CompetitionBasicSchema = z.object({
  id_competicion: z.number(),
  espn_slug: z.string(),
  nombre: z.string(),
  temporada: z.number(),
  pais: z.string(),
  logo_url: z.string().nullable().optional(),
});

export type CompetitionBasic = z.infer<typeof CompetitionBasicSchema>;

export const MatchBasicResponseSchema = z.object({
  id_partido: z.number(),
  id_competicion: z.number(),
  espn_id: z.string(),
  hora_inicio: z.string(),
  estado: z.enum(['programado', 'en_juego', 'medio_tiempo', 'finalizado', 'postergado', 'cancelado']),
  resultado_local: z.number().nullable(),
  resultado_visitante: z.number().nullable(),
  minuto_juego: z.number().nullable(),
  arbitro: z.string().nullable(),
  jornada: z.string().nullable(),
  temporada: z.number().optional(),
  juega: z.array(JuegaResponseSchema).default(() => []),
  competicion: CompetitionBasicSchema.nullable().optional(),
  probabilities: z.object({
    prob_local: z.number(),
    prob_empate: z.number(),
    prob_visitante: z.number(),
  }).nullable().optional(),
});

export type MatchBasicResponse = z.infer<typeof MatchBasicResponseSchema>;

export const MatchDetailResponseSchema = MatchBasicResponseSchema.extend({
  eventos: z.array(EventResponseSchema).default(() => []),
  detalles_avanzados: z.record(z.string(), z.unknown()).nullable().optional(),
  historial: HistorialResponseSchema.nullable().optional(),
  /** Estadísticas comparativas reales (solo si están en BD), agrupadas por sección. */
  estadisticas: z.array(
    z.object({
      nombre: z.string(),
      seccion: z.string().nullable().optional(),
      valor_local: z.union([z.number(), z.string()]).nullable().optional(),
      valor_visitante: z.union([z.number(), z.string()]).nullable().optional(),
      /** "numero" | "porcentaje" */
      formato: z.string().nullable().optional(),
      valor_local_display: z.string().nullable().optional(),
      valor_visitante_display: z.string().nullable().optional(),
      destacar_local: z.boolean().optional(),
      destacar_visita: z.boolean().optional(),
    })
  ).default(() => []),
  /** Alineaciones por lado: { local, visitante }. */
  alineaciones: z
    .record(
      z.string(),
      z.object({
        esquema: z.string().nullable().optional(),
        titulares: z.array(
          z.object({
            dorsal: z.string().nullable().optional(),
            nombre: z.string(),
            posicion: z.string().nullable().optional(),
            es_titular: z.boolean().default(false),
            evento: z.string().nullable().optional(),
          })
        ).default(() => []),
        suplentes: z.array(
          z.object({
            dorsal: z.string().nullable().optional(),
            nombre: z.string(),
            posicion: z.string().nullable().optional(),
            es_titular: z.boolean().default(false),
            evento: z.string().nullable().optional(),
          })
        ).default(() => []),
      })
    )
    .optional(),
  /** Contexto real desde BD: posición, racha, H2H. */
  contexto: z
    .object({
      posicion_local: z.number().nullable().optional(),
      posicion_visitante: z.number().nullable().optional(),
      racha_local: z.string().nullable().optional(),
      racha_visitante: z.string().nullable().optional(),
      h2h: z.array(
        z.object({
          id_partido: z.number().nullable().optional(),
          espn_id: z.string().nullable().optional(),
          fecha_hora: z.string(),
          resultado_local: z.number().nullable().optional(),
          resultado_visitante: z.number().nullable().optional(),
          estado: z.string(),
          origen: z.string().optional(),
          equipo_local: z.string().nullable().optional(),
          equipo_visitante: z.string().nullable().optional(),
        })
      ).default(() => []),
    })
    .nullable()
    .optional(),
});

export type MatchDetailResponse = z.infer<typeof MatchDetailResponseSchema>;
export type MatchStatistic = MatchDetailResponse['estadisticas'][number];
export type MatchAlineaciones = NonNullable<MatchDetailResponse['alineaciones']>;

export const MatchListResponseSchema = z.object({
  partidos: z.array(MatchBasicResponseSchema),
  total: z.number(),
  limit: z.number(),
  offset: z.number(),
});

export type MatchListResponse = z.infer<typeof MatchListResponseSchema>;

export const ProbabilitySchema = z.object({
  prob_local: z.number(),
  prob_empate: z.number(),
  prob_visitante: z.number(),
  timestamp: z.string().optional(),
  historial: z.array(z.object({
    minuto: z.number(),
    prob_local: z.number(),
    prob_empate: z.number(),
    prob_visitante: z.number(),
  })).default(() => []),
});

export type Probability = z.infer<typeof ProbabilitySchema>;

// ============================================
// SIMULATOR
// ============================================
export const SimulatorStatusSchema = z.object({
  activo: z.boolean(),
  id_partido: z.number().nullable(),
  minuto_actual: z.number(),
  auto_play: z.boolean(),
  interval_seconds: z.number(),
  velocidad: z.number(),
  goles_local: z.number(),
  goles_visitante: z.number(),
  probabilidades: z.object({
    local: z.number(),
    empate: z.number(),
    visitante: z.number(),
  }),
  eventos: z.array(z.object({
    minuto: z.number(),
    tipo: z.string(),
    descripcion: z.string(),
  })),
});

export type SimulatorStatus = z.infer<typeof SimulatorStatusSchema>;

export const SimulatorStartSchema = z.object({
  id_partido: z.number().optional(),
  auto_play: z.boolean().default(true),
  interval_seconds: z.number().default(2.0),
});

export type SimulatorStart = z.infer<typeof SimulatorStartSchema>;

export const SimulatorTickSchema = z.object({
  steps: z.number().default(1),
});

export type SimulatorTick = z.infer<typeof SimulatorTickSchema>;

// ============================================
// COMPETITIONS
// ============================================
export const CompetitionSpecializationSchema = z.object({
  tipo: z.string().optional(),
  cantidad_fechas: z.number().nullable().optional(),
  formato_texto: z.string().nullable().optional(),
  existen_vueltas: z.boolean().nullable().optional(),
});

export type CompetitionSpecialization = z.infer<typeof CompetitionSpecializationSchema>;

export const CompetitionResponseSchema = z.object({
  id_competicion: z.number(),
  espn_slug: z.string(),
  nombre: z.string(),
  temporada: z.number(),
  pais: z.string(),
  logo_url: z.string().nullable().optional(),
  especializacion: CompetitionSpecializationSchema.nullable().optional(),
});

export type CompetitionResponse = z.infer<typeof CompetitionResponseSchema>;

export const CompetitionListResponseSchema = z.object({
  competiciones: z.array(CompetitionResponseSchema),
  total: z.number(),
});

export type CompetitionListResponse = z.infer<typeof CompetitionListResponseSchema>;

export const StandingResponseSchema = z.object({
  id_posicion: z.number(),
  id_competicion: z.number(),
  id_equipo: z.number(),
  temporada: z.number(),
  grupo: z.string(),
  posicion: z.number(),
  puntos: z.number(),
  jugados: z.number(),
  ganados: z.number(),
  empatados: z.number(),
  perdidos: z.number(),
  goles_favor: z.number(),
  goles_contra: z.number(),
  diferencia_gol: z.number(),
  forma: z.string().nullable().optional(),
  updated_at: z.string(),
  equipo_nombre: z.string().nullable().optional(),
  equipo_escudo: z.string().nullable().optional(),
});

export type StandingResponse = z.infer<typeof StandingResponseSchema>;

export const StandingListResponseSchema = z.object({
  posiciones: z.array(StandingResponseSchema),
  competicion_id: z.number(),
  temporada: z.number(),
  grupos: z.array(z.string()),
});

export type StandingListResponse = z.infer<typeof StandingListResponseSchema>;

// ============================================
// TEAMS
// ============================================
export const TeamDetailSchema = TeamBasicSchema.extend({
  elo_rating: z.number().nullable().optional(),
  ultimos_partidos: z.array(z.unknown()).default(() => []),
  proximos_partidos: z.array(z.unknown()).default(() => []),
  plantel: z.array(z.unknown()).default(() => []),
});

export type TeamDetail = z.infer<typeof TeamDetailSchema>;

export const TeamListResponseSchema = z.object({
  equipos: z.array(TeamBasicSchema),
  total: z.number(),
  limit: z.number(),
  offset: z.number(),
});

export type TeamListResponse = z.infer<typeof TeamListResponseSchema>;

export const PlayerBasicSchema = z.object({
  id_jugador: z.number(),
  espn_id: z.string().nullable().optional(),
  nombre: z.string(),
  posicion: z.string().nullable().optional(),
  nacionalidad: z.string().nullable().optional(),
});

export type PlayerBasic = z.infer<typeof PlayerBasicSchema>;

export const PlayerListResponseSchema = z.object({
  jugadores: z.array(PlayerBasicSchema),
  total: z.number(),
});

export type PlayerListResponse = z.infer<typeof PlayerListResponseSchema>;

// ============================================
// FAVORITES
// ============================================
export const FavoriteTeamSchema = z.object({
  id_equipo: z.number(),
  nombre: z.string(),
  escudo_url: z.string().nullable(),
  pais: z.string().nullable(),
  estadio: z.string().nullable().optional(),
  tipo_alerta: z.enum([
    'todos',
    'gol',
    'tarjeta',
    'inicio_fin',
    'probabilidad',
    'inicio',
    'final',
    'none',
    '',
  ]),
  chat_id_telegram: z.string().nullable().optional(),
});

export type FavoriteTeam = z.infer<typeof FavoriteTeamSchema>;

export const FavoritesResponseSchema = z.object({
  equipos: z.array(FavoriteTeamSchema),
  total: z.number(),
});

export type FavoritesResponse = z.infer<typeof FavoritesResponseSchema>;

export const TipoAlertaUpdateSchema = z.object({
  tipo_alerta: z.enum([
    'todos',
    'gol',
    'tarjeta',
    'inicio_fin',
    'probabilidad',
    'inicio',
    'final',
    'none',
    '',
  ]),
});

export type TipoAlertaUpdate = z.infer<typeof TipoAlertaUpdateSchema>;

export const TelegramLinkUpdateSchema = z.object({
  chat_id_telegram: z.string().nullable(),
});

export type TelegramLinkUpdate = z.infer<typeof TelegramLinkUpdateSchema>;

export const TelegramStatusDTOSchema = z.object({
  bot_configurado: z.boolean(),
  vinculado: z.boolean(),
  chat_id_telegram: z.string().nullable(),
});

export type TelegramStatusDTO = z.infer<typeof TelegramStatusDTOSchema>;

export const TelegramLinkResponseSchema = z.object({
  deep_link: z.string(),
  bot_username: z.string(),
  expires_at: z.string(),
});

export type TelegramLinkResponse = z.infer<typeof TelegramLinkResponseSchema>;

export const TelegramVerifyResponseSchema = z.object({
  vinculado: z.boolean(),
  chat_id_telegram: z.string().nullable(),
  mensaje: z.string(),
});

export type TelegramVerifyResponse = z.infer<typeof TelegramVerifyResponseSchema>;

export const TelegramTestResponseSchema = z.object({
  enviado: z.boolean(),
  chat_id_telegram: z.string().nullable(),
  mensaje: z.string(),
});

export type TelegramTestResponse = z.infer<typeof TelegramTestResponseSchema>;

export const TelegramUnlinkResponseSchema = z.object({
  vinculado: z.boolean(),
  chat_id_telegram: z.string().nullable(),
  mensaje: z.string(),
});

export type TelegramUnlinkResponse = z.infer<typeof TelegramUnlinkResponseSchema>;

// ============================================
// TEAM OVERVIEW (Mis Equipos - lectura de BD real)
// ============================================
export const PosicionActualSchema = z.object({
  posicion: z.number().nullable().optional(),
  competicion: z.string().nullable().optional(),
  pj: z.number().nullable().optional(),
  g: z.number().nullable().optional(),
  e: z.number().nullable().optional(),
  p: z.number().nullable().optional(),
  gf: z.number().nullable().optional(),
  gc: z.number().nullable().optional(),
  dg: z.number().nullable().optional(),
  pts: z.number().nullable().optional(),
});

export type PosicionActual = z.infer<typeof PosicionActualSchema>;

export const PartidoOverviewSchema = z.object({
  id_partido: z.number(),
  fecha_hora: z.string().nullable().optional(),
  competicion: z.string().nullable().optional(),
  rival_nombre: z.string().nullable().optional(),
  rival_escudo_url: z.string().nullable().optional(),
  es_local: z.boolean(),
  estado: z.string(),
  goles_equipo: z.number().nullable().optional(),
  goles_rival: z.number().nullable().optional(),
  resultado: z.enum(['G', 'E', 'P']).nullable().optional(),
});

export type PartidoOverview = z.infer<typeof PartidoOverviewSchema>;

export const NoticiaOverviewSchema = z.object({
  id_noticia: z.number(),
  titulo: z.string(),
  contenido: z.string(),
  fecha: z.string().nullable().optional(),
  external_url: z.string().nullable().optional(),
});

export type NoticiaOverview = z.infer<typeof NoticiaOverviewSchema>;

export const TeamOverviewSchema = TeamBasicSchema.extend({
  posicion_actual: PosicionActualSchema.nullable().optional(),
  elo_rating: z.number().nullable().optional(),
  proximos_partidos: z.array(PartidoOverviewSchema).default(() => []),
  ultimos_resultados: z.array(PartidoOverviewSchema).default(() => []),
  noticias: z.array(NoticiaOverviewSchema).default(() => []),
  jugadores: z.array(z.unknown()).default(() => []),
  tiene_jugadores: z.boolean().default(false),
});

export type TeamOverview = z.infer<typeof TeamOverviewSchema>;

export const FavoriteCreateSchema = z.object({
  tipo_alerta: z.enum(['todos', 'goles', 'inicio', 'final', 'ninguno']).default('todos'),
});

export type FavoriteCreate = z.infer<typeof FavoriteCreateSchema>;

// ============================================
// CHAT
// ============================================
export const ChatMessageSchema = z.object({
  role: z.enum(['user', 'assistant', 'system']),
  content: z.string(),
});

export type ChatMessage = z.infer<typeof ChatMessageSchema>;

export const ChatRequestSchema = z.object({
  message: z.string().min(1),
  id_partido: z.number().nullable().optional(),
  history: z.array(ChatMessageSchema).default(() => []),
});

export type ChatRequest = z.infer<typeof ChatRequestSchema>;

export const ChatResponseSchema = z.object({
  reply: z.string(),
  sources: z.array(z.string()).default(() => []),
  used_llm: z.boolean(),
  context: z.record(z.string(), z.unknown()).optional(),
});

export type ChatResponse = z.infer<typeof ChatResponseSchema>;

// ============================================
// REPORTS
// ============================================
export const OverviewReportSchema = z.object({
  total_partidos: z.number(),
  partidos_en_vivo: z.number(),
  partidos_finalizados: z.number(),
  competiciones_activas: z.number(),
  total_equipos: z.number(),
  total_usuarios: z.number(),
  registros_historial: z.number(),
});

export type OverviewReport = z.infer<typeof OverviewReportSchema>;

export const EloRankingItemSchema = z.object({
  posicion: z.number(),
  equipo_id: z.number(),
  equipo_nombre: z.string(),
  equipo_escudo: z.string().nullable(),
  elo_rating: z.number(),
  puntos: z.number(),
  diferencia_gol: z.number(),
});

export type EloRankingItem = z.infer<typeof EloRankingItemSchema>;

export const EloRankingReportSchema = z.object({
  ranking: z.array(EloRankingItemSchema),
  total: z.number(),
});

export type EloRankingReport = z.infer<typeof EloRankingReportSchema>;

export const ProbabilityAccuracyItemSchema = z.object({
  id_partido: z.number(),
  match_id: z.string(),
  local: z.string(),
  visitante: z.string(),
  resultado_real: z.enum(['local', 'empate', 'visitante']),
  prob_local: z.number(),
  prob_empate: z.number(),
  prob_visitante: z.number(),
  acierto: z.boolean(),
  brier_score: z.number(),
});

export type ProbabilityAccuracyItem = z.infer<typeof ProbabilityAccuracyItemSchema>;

export const ProbabilityAccuracyReportSchema = z.object({
  total_partidos: z.number(),
  aciertos: z.number(),
  precision: z.number(),
  brier_score_promedio: z.number(),
  detalles: z.array(ProbabilityAccuracyItemSchema),
});

export type ProbabilityAccuracyReport = z.infer<typeof ProbabilityAccuracyReportSchema>;

export const AuditLogItemSchema = z.object({
  id_auditoria: z.number(),
  fecha: z.string(),
  servicio: z.string(),
  operacion: z.string(),
  estado: z.string(),
  latencia_ms: z.number().nullable().optional(),
  detalle: z.string().nullable().optional(),
});

export type AuditLogItem = z.infer<typeof AuditLogItemSchema>;

export const AuditLogsResponseSchema = z.object({
  logs: z.array(AuditLogItemSchema),
  total: z.number(),
  limit: z.number(),
  offset: z.number(),
});

export type AuditLogsResponse = z.infer<typeof AuditLogsResponseSchema>;

// ============================================
// AUTH
// ============================================
export const UserBaseSchema = z.object({
  correo: z.string().email(),
  nombre_usuario: z.string().min(3).max(50),
});

export type UserBase = z.infer<typeof UserBaseSchema>;

export const UserCreateSchema = UserBaseSchema.extend({
  contrasena: z.string().min(8).max(100),
});

export type UserCreate = z.infer<typeof UserCreateSchema>;

export const UserLoginSchema = z.object({
  username_or_email: z.string().min(3),
  contrasena: z.string().min(1),
});

export type UserLogin = z.infer<typeof UserLoginSchema>;

export const UserResponseSchema = z.object({
  id_usuario: z.number(),
  correo: z.string().email(),
  nombre_usuario: z.string(),
  es_admin: z.boolean(),
  fecha_registro: z.string().nullable().optional(),
});

export type UserResponse = z.infer<typeof UserResponseSchema>;

export const TokenSchema = z.object({
  access_token: z.string(),
  token_type: z.string(),
  user: UserResponseSchema,
});

export type Token = z.infer<typeof TokenSchema>;

export const TokenDataSchema = z.object({
  user_id: z.number().optional(),
});

export type TokenData = z.infer<typeof TokenDataSchema>;

// ============================================
// WEBSOCKET MESSAGES
// ============================================
export const WSLiveSnapshotSchema = z.object({
  type: z.literal('live_snapshot'),
  timestamp: z.string(),
  matches: z.array(z.object({
    id_partido: z.number(),
    espn_id: z.string(),
    estado: z.enum(['programado', 'en_juego', 'medio_tiempo', 'finalizado', 'postergado', 'cancelado']),
    resultado_local: z.number().nullable(),
    resultado_visitante: z.number().nullable(),
    minuto_juego: z.number().nullable(),
    juega: z.array(z.object({
      id_equipo: z.number(),
      tipo: z.enum(['local', 'visitante']),
      equipo: TeamBasicSchema,
    })),
    probabilities: z.object({
      prob_local: z.number(),
      prob_empate: z.number(),
      prob_visitante: z.number(),
    }).nullable().optional(),
  })),
});

export type WSLiveSnapshot = z.infer<typeof WSLiveSnapshotSchema>;

export const WSSnapshotSchema = z.object({
  type: z.literal('snapshot'),
  timestamp: z.string(),
  match: MatchBasicResponseSchema,
  probabilities: HistorialResponseSchema.nullable().optional(),
  events: z.array(EventResponseSchema),
});

export type WSSnapshot = z.infer<typeof WSSnapshotSchema> & {
  estadisticas?: MatchDetailResponse['estadisticas'];
  alineaciones?: MatchDetailResponse['alineaciones'];
};

export const WSMatchUpdateSchema = z.object({
  type: z.literal('match_update'),
  timestamp: z.string(),
  match: MatchBasicResponseSchema,
});

export type WSMatchUpdate = z.infer<typeof WSMatchUpdateSchema>;

export const WSMatchEventSchema = z.object({
  type: z.literal('match_event'),
  timestamp: z.string(),
  match_id: z.number().nullable().optional(),
  event: EventResponseSchema,
});

export type WSMatchEvent = z.infer<typeof WSMatchEventSchema>;

export const WSProbabilityUpdateSchema = z.object({
  type: z.literal('probability_update'),
  timestamp: z.string(),
  match_id: z.number().nullable().optional(),
  probabilities: z.object({
    prob_local: z.number(),
    prob_empate: z.number(),
    prob_visitante: z.number(),
  }),
});

export type WSProbabilityUpdate = z.infer<typeof WSProbabilityUpdateSchema>;

export const WSLiveSummarySchema = z.object({
  type: z.literal('live_summary'),
  timestamp: z.string(),
  matches: z.array(z.object({
    id_partido: z.number(),
    espn_id: z.string(),
    estado: z.enum(['programado', 'en_juego', 'medio_tiempo', 'finalizado', 'postergado', 'cancelado']),
    resultado_local: z.number().nullable(),
    resultado_visitante: z.number().nullable(),
    minuto_juego: z.number().nullable(),
    juega: z.array(z.object({
      id_equipo: z.number(),
      tipo: z.enum(['local', 'visitante']),
      equipo: TeamBasicSchema,
    })),
    probabilities: z.object({
      prob_local: z.number(),
      prob_empate: z.number(),
      prob_visitante: z.number(),
    }).nullable().optional(),
  })),
});

export type WSLiveSummary = z.infer<typeof WSLiveSummarySchema>;

export interface WSMatchStats {
  type: 'match_stats';
  timestamp: string;
  match_id: number;
  match?: Partial<MatchBasicResponse>;
  stats?: Record<'local' | 'visitante', BackendTeamStats>;
  estadisticas: MatchDetailResponse['estadisticas'];
}

export interface WSMatchLineups {
  type: 'match_lineups';
  timestamp: string;
  match_id: number;
  match?: Partial<MatchBasicResponse>;
  alineaciones: MatchDetailResponse['alineaciones'];
}

export type WSMessage = 
  | WSLiveSnapshot
  | WSSnapshot
  | WSMatchUpdate
  | WSMatchEvent
  | WSProbabilityUpdate
  | WSLiveSummary
  | WSMatchStats
  | WSMatchLineups;

export type WSMessageType = WSMessage['type'];

// ============================================
// NEWS
// ============================================
export const LigaDisponibleSchema = z.object({
  slug: z.string(),
  nombre: z.string(),
});

export type LigaDisponible = z.infer<typeof LigaDisponibleSchema>;

export const NewsItemSchema = z.object({
  id: z.string(),
  titulo: z.string(),
  resumen: z.string().nullable().optional(),
  imagen_url: z.string().nullable().optional(),
  url: z.string(),
  fuente: z.string(),
  liga_slug: z.string(),
  liga_nombre: z.string(),
  fecha_publicacion: z.string(),
  idioma: z.string().nullable().optional(),
});

export type NewsItem = z.infer<typeof NewsItemSchema>;

export const NewsListResponseSchema = z.object({
  noticias: z.array(NewsItemSchema),
  total: z.number(),
  limit: z.number(),
  offset: z.number(),
  ligas_disponibles: z.array(
    z.object({ slug: z.string(), nombre: z.string() })
  ),
  actualizado_at: z.string(),
});

export type NewsListResponse = z.infer<typeof NewsListResponseSchema>;

// ============================================
// NOTIFICATIONS
// ============================================
export const EquipoFavoritoNotificacionSchema = z.object({
  id_equipo: z.number(),
  nombre: z.string(),
  escudo_url: z.string().nullable().optional(),
});

export type EquipoFavoritoNotificacion = z.infer<typeof EquipoFavoritoNotificacionSchema>;

export const NotificationItemSchema = z.object({
  id: z.string(),
  tipo: z.enum(['match', 'news']),
  categoria: z.enum(['live', 'upcoming', 'finished', 'news']),
  equipo_favorito: EquipoFavoritoNotificacionSchema,
  titulo: z.string(),
  subtitulo: z.string(),
  url_destino: z.string(),
  timestamp: z.string(),
  match_id: z.number().nullable().optional(),
  news_id: z.string().nullable().optional(),
  es_en_vivo: z.boolean(),
  es_externo: z.boolean(),
  imagen_url: z.string().nullable().optional(),
  metadata: z.record(z.string(), z.unknown()),
});

export type NotificationItem = z.infer<typeof NotificationItemSchema>;

export const NotificationsResponseSchema = z.object({
  items: z.array(NotificationItemSchema),
  total: z.number(),
  live_count: z.number(),
  favoritos_count: z.number(),
  actualizado_en: z.string(),
});

export type NotificationsResponse = z.infer<typeof NotificationsResponseSchema>;

// ============================================
// SYNC
// ============================================
export const SyncResponseSchema = z.object({
  mensaje: z.string(),
  partidos_actualizados: z.number(),
  competiciones_actualizadas: z.number(),
  duracion_ms: z.number(),
});

export type SyncResponse = z.infer<typeof SyncResponseSchema>;

// ============================================
// ADMIN PANEL
// ============================================
export interface AdminBackupFileInfo {
  nombre: string;
  fecha: string;
  tamano_bytes: number;
}

export interface AdminBackupListResponse {
  backups: AdminBackupFileInfo[];
  total: number;
  limit: number;
  offset: number;
}

export interface AdminBackupCreateResponse {
  mensaje: string;
  archivo: string;
  tamano_bytes: number;
  checksum_sha256?: string | null;
}

export interface AdminKPIResponse {
  usuarios_totales: number;
  usuarios_activos: number;
  usuarios_admins: number;
  partidos_hoy: number;
  partidos_en_juego: number;
  partidos_medio_tiempo: number;
  partidos_programado: number;
  partidos_finalizado: number;
  eventos_recientes_24h: number;
  ultimo_backup: AdminBackupFileInfo | null;
}

export interface AdminSchedulerJob {
  id: string;
  trigger: string;
  next_run_time: string | null;
}

export interface AdminSubsystemStatus {
  nombre: string;
  disponible: boolean;
  detalle: string;
  jobs?: AdminSchedulerJob[];
}

export interface AdminSystemStatusResponse {
  subsistemas: AdminSubsystemStatus[];
  partidos_por_estado: Record<string, number>;
  backlog_enriquecimiento: number;
  suscripciones_telegram: number;
  flags_config: Record<string, boolean | number>;
}

export interface AdminReporte {
  id_reporte: number;
  id_usuario: number | null;
  nombre_usuario: string | null;
  tipo: string;
  referencia: string | null;
  descripcion: string;
  estado: string;
  nota_admin: string | null;
  creado_at: string;
  resuelto_at: string | null;
  resuelto_por: number | null;
}

export interface AdminReporteListResponse {
  reportes: AdminReporte[];
  total: number;
  conteo_por_estado: Record<string, number>;
  limit: number;
  offset: number;
}

export interface AdminReporteUpdate {
  estado: string;
  nota_admin: string | null;
}

export interface AdminReporteCreate {
  tipo: string;
  referencia?: string | null;
  descripcion: string;
}

// ============================================
// REPORTES DE USUARIO (GET /api/reports/me)
// ============================================
export interface ReporteMe {
  id_reporte: number;
  tipo: string;
  referencia: string | null;
  descripcion: string;
  estado: string;
  creado_at: string;
  resuelto_at: string | null;
}

export type ReporteMeList = ReporteMe[];

export interface AdminUserItem {
  id_usuario: number;
  correo: string;
  nombre_usuario: string;
  es_admin: boolean;
  activo: boolean;
  fecha_registro: string | null;
  telegram_vinculado: boolean;
}

export interface AdminUserListResponse {
  usuarios: AdminUserItem[];
  total: number;
  limit: number;
  offset: number;
}

export interface AdminUserUpdate {
  es_admin?: boolean;
  activo?: boolean;
}

export interface AdminMessageResponse {
  mensaje: string;
  user_id?: number | null;
}

export interface AdminSimulationSummary {
  match_id: number;
  state: string;
  auto_play: boolean;
  interval_seconds: number;
  current_minute: number;
  goals_local: number;
  goals_visitante: number;
}

export interface AdminSimulationListResponse {
  simulaciones: AdminSimulationSummary[];
  total: number;
}

export interface AdminSyncResponse {
  mensaje: string;
  partido_procesados: number;
  candidatos: number;
  enriquecidos: number;
  errores: string[];
}

// Contrato real de /api/simulator (usado por la tab Simulador Eventos)
export interface BackendSimulatorEvent {
  nro_evento?: number;
  espn_event_key?: string;
  tipo: string;
  descripcion: string;
  minuto?: number;
  origen?: string;
  fecha_registro?: string | null;
}

export interface BackendSimulatorActionResponse {
  match_id: number;
  state: string;
  minute?: number | null;
  goals_local?: number | null;
  goals_visitante?: number | null;
  events?: BackendSimulatorEvent[] | null;
}

export interface BackendTeamStats {
  posesion: number;
  remates_totales: number;
  remates_al_arco: number;
  corners: number;
  faltas: number;
  offsides: number;
  tarjetas_amarillas: number;
  tarjetas_rojas: number;
  atajadas: number;
  pases: number;
  pases_precisos: number;
  precision_pases: number;
}

export type BackendStatsUpdate = {
  local?: Partial<BackendTeamStats>;
  visitante?: Partial<BackendTeamStats>;
};

export interface BackendStatsUpdateResponse {
  match_id: number;
  stats: Record<'local' | 'visitante', BackendTeamStats>;
  estadisticas: MatchDetailResponse['estadisticas'];
}

export interface BackendLineupsResponse {
  match_id: number;
  alineaciones: NonNullable<MatchDetailResponse['alineaciones']>;
  esquemas?: Record<'local' | 'visitante', string>;
}

export interface BackendSimulatorStatusResponse {
  match_id: number;
  exists: boolean;
  state?: string | null;
  auto_play?: boolean | null;
  interval_seconds?: number | null;
  current_minute?: number | null;
  goals_local?: number | null;
  goals_visitante?: number | null;
  red_cards_local?: number | null;
  red_cards_visitante?: number | null;
  yellow_cards_local?: number | null;
  yellow_cards_visitante?: number | null;
  estadisticas?: MatchDetailResponse['estadisticas'];
  alineaciones?: MatchDetailResponse['alineaciones'];
  stats?: Record<'local' | 'visitante', BackendTeamStats>;
  events?: BackendSimulatorEvent[];
}