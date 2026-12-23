import type {
  MatchDetailResponse,
  MatchListResponse,
  Probability,
  SimulatorStatus,
  SimulatorStart,
  SimulatorTick,
  CompetitionListResponse,
  StandingListResponse,
  TeamDetail,
  TeamListResponse,
  FavoriteTeam,
  FavoritesResponse,
  FavoriteCreate,
  ChatRequest,
  ChatResponse,
  OverviewReport,
  EloRankingReport,
  ProbabilityAccuracyReport,
  UserResponse,
  UserLogin,
  UserCreate,
  Token,
  SyncResponse,
  WSMessage,
  TipoAlertaUpdate,
  TelegramLinkUpdate,
  TelegramStatusDTO,
  TelegramLinkResponse,
  TelegramVerifyResponse,
  TelegramTestResponse,
  TelegramUnlinkResponse,
  TeamOverview,
  AdminBackupListResponse,
  AdminBackupCreateResponse,
  AdminKPIResponse,
  AdminSystemStatusResponse,
  AdminUserListResponse,
  AdminUserUpdate,
  AdminMessageResponse,
  AdminReporteListResponse,
  AdminReporteUpdate,
  AdminReporte,
  AdminReporteCreate,
  ReporteMeList,
  AdminSimulationListResponse,
  AdminSyncResponse,
  BackendSimulatorActionResponse,
  BackendSimulatorStatusResponse,
  BackendStatsUpdate,
  BackendStatsUpdateResponse,
  BackendLineupsResponse,
  NewsListResponse,
  NotificationsResponse,
} from '@/lib/types';

const API_URL = process.env.NEXT_PUBLIC_API_URL || 'http://localhost:8000';
const WS_URL = process.env.NEXT_PUBLIC_WS_URL || 'ws://localhost:8000';

interface WSHandlers {
  onMessage: (msg: WSMessage) => void;
  onError?: (err: Event) => void;
  onClose?: () => void;
  onOpen?: () => void;
}

class ApiClient {
  private token: string | null = null;
  private wsConnections: Map<string, WebSocket> = new Map();
  private wsHandlers: Map<string, WSHandlers> = new Map();
  private wsConnectPromises: Map<string, Promise<WebSocket>> = new Map();
  private cancelledSockets: WeakSet<WebSocket> = new WeakSet();

  setToken(token: string | null) {
    this.token = token;
  }

  private getHeaders(): HeadersInit {
    const headers: HeadersInit = {
      'Content-Type': 'application/json',
    };
    if (this.token) {
      headers['Authorization'] = `Bearer ${this.token}`;
    }
    return headers;
  }

  private async request<T>(endpoint: string, options: RequestInit = {}): Promise<T> {
    const response = await fetch(`${API_URL}${endpoint}`, {
      ...options,
      headers: {
        ...this.getHeaders(),
        ...options.headers,
      },
    });

    if (!response.ok) {
      const error = await response.json().catch(() => ({ detail: 'Error desconocido' }));
      throw new Error(error.detail || `HTTP ${response.status}`);
    }

    if (response.status === 204) {
      return undefined as T;
    }

    return response.json();
  }

  // ============================================
  // MATCHES
  // ============================================
  async getMatches(params?: { 
    fecha?: string;
    estado?: string; 
    competicion_id?: number;
    id_competicion?: number;
    limit?: number; 
    offset?: number 
  }): Promise<MatchListResponse> {
    const searchParams = new URLSearchParams();
    if (params) {
      Object.entries(params).forEach(([key, value]) => {
        if (value !== undefined) searchParams.set(key, String(value));
      });
    }
    return this.request<MatchListResponse>(`/api/matches?${searchParams.toString()}`);
  }

  async getMatch(id: number): Promise<MatchDetailResponse> {
    return this.request<MatchDetailResponse>(`/api/matches/${id}`);
  }

  async getMatchProbabilities(id: number): Promise<Probability> {
    return this.request<Probability>(`/api/matches/${id}/probabilities`);
  }

  async refreshMatch(id: number): Promise<MatchDetailResponse> {
    return this.request<MatchDetailResponse>(`/api/matches/${id}/refresh`, {
      method: 'POST',
    });
  }

  async recalculateProbabilities(id: number): Promise<Probability> {
    return this.request<Probability>(`/api/matches/${id}/probabilities/recalculate`, {
      method: 'POST',
    });
  }

  // ============================================
  // SIMULATOR
  // ============================================
  async getSimulatorStatus(): Promise<SimulatorStatus> {
    return this.request<SimulatorStatus>('/api/simulator/status');
  }

  async startSimulator(data: SimulatorStart): Promise<SimulatorStatus> {
    return this.request<SimulatorStatus>('/api/simulator/start', {
      method: 'POST',
      body: JSON.stringify(data),
    });
  }

  async tickSimulator(idPartido: number, data: SimulatorTick): Promise<SimulatorStatus> {
    return this.request<SimulatorStatus>(`/api/simulator/${idPartido}/tick`, {
      method: 'POST',
      body: JSON.stringify(data),
    });
  }

  async stopSimulator(idPartido: number): Promise<SimulatorStatus> {
    return this.request<SimulatorStatus>(`/api/simulator/${idPartido}/stop`, {
      method: 'POST',
    });
  }

  async resetSimulator(idPartido: number): Promise<SimulatorStatus> {
    return this.request<SimulatorStatus>(`/api/simulator/${idPartido}/reset`, {
      method: 'POST',
    });
  }

  // ============================================
  // COMPETITIONS
  // ============================================
  async getCompetitions(): Promise<CompetitionListResponse> {
    return this.request<CompetitionListResponse>('/api/competitions');
  }

  async getCompetitionStandings(id: number): Promise<StandingListResponse> {
    return this.request<StandingListResponse>(`/api/competitions/${id}/standings`);
  }

  async syncCompetition(id: number, seasonYear?: number): Promise<SyncResponse> {
    return this.request<SyncResponse>(`/api/competitions/${id}/sync`, {
      method: 'POST',
      body: JSON.stringify({ season_year: seasonYear }),
    });
  }

  // ============================================
  // NEWS
  // ============================================
  async getNews(params?: {
    liga?: string;
    q?: string;
    limit?: number;
    offset?: number;
  }): Promise<NewsListResponse> {
    const searchParams = new URLSearchParams();
    if (params) {
      Object.entries(params).forEach(([key, value]) => {
        if (value !== undefined && value !== '') searchParams.set(key, String(value));
      });
    }
    return this.request<NewsListResponse>(`/api/news?${searchParams.toString()}`);
  }

  // ============================================
  // NOTIFICATIONS
  // ============================================
  async getNotifications(params?: { limit?: number }): Promise<NotificationsResponse> {
    const searchParams = new URLSearchParams();
    if (params?.limit !== undefined) searchParams.set('limit', String(params.limit));
    const qs = searchParams.toString();
    return this.request<NotificationsResponse>(`/api/notifications${qs ? `?${qs}` : ''}`);
  }

  // ============================================
  // TEAMS
  // ============================================
  async getTeams(params?: { limit?: number; offset?: number; search?: string }): Promise<TeamListResponse> {
    const searchParams = new URLSearchParams();
    if (params) {
      Object.entries(params).forEach(([key, value]) => {
        if (value !== undefined) searchParams.set(key, String(value));
      });
    }
    return this.request<TeamListResponse>(`/api/teams?${searchParams.toString()}`);
  }

  async getTeam(id: number): Promise<TeamDetail> {
    return this.request<TeamDetail>(`/api/teams/${id}`);
  }

  // ============================================
  // FAVORITES
  // ============================================
  async getFavorites(): Promise<FavoritesResponse> {
    return this.request<FavoritesResponse>('/api/favorites');
  }

  async addFavorite(teamId: number, data: FavoriteCreate): Promise<FavoriteTeam> {
    return this.request<FavoriteTeam>(`/api/favorites/teams/${teamId}`, {
      method: 'POST',
      body: JSON.stringify(data),
    });
  }

  async removeFavorite(teamId: number): Promise<void> {
    return this.request<void>(`/api/favorites/teams/${teamId}`, {
      method: 'DELETE',
    });
  }

  async updateTipoAlerta(teamId: number, data: TipoAlertaUpdate): Promise<FavoriteTeam> {
    return this.request<FavoriteTeam>(`/api/favorites/teams/${teamId}/alert`, {
      method: 'PATCH',
      body: JSON.stringify(data),
    });
  }

  async updateChatIdTelegram(teamId: number, data: TelegramLinkUpdate): Promise<FavoriteTeam> {
    return this.request<FavoriteTeam>(`/api/favorites/teams/${teamId}/telegram`, {
      method: 'PATCH',
      body: JSON.stringify(data),
    });
  }

  async getTelegramStatus(): Promise<TelegramStatusDTO> {
    return this.request<TelegramStatusDTO>('/api/favorites/telegram/status');
  }

  async createTelegramLink(): Promise<TelegramLinkResponse> {
    return this.request<TelegramLinkResponse>('/api/favorites/telegram/link', {
      method: 'POST',
    });
  }

  async verifyTelegramLink(): Promise<TelegramVerifyResponse> {
    return this.request<TelegramVerifyResponse>('/api/favorites/telegram/verify', {
      method: 'POST',
    });
  }

  async sendTelegramTest(): Promise<TelegramTestResponse> {
    return this.request<TelegramTestResponse>('/api/favorites/telegram/test', {
      method: 'POST',
    });
  }

  async unlinkTelegram(): Promise<TelegramUnlinkResponse> {
    return this.request<TelegramUnlinkResponse>('/api/favorites/telegram/link', {
      method: 'DELETE',
    });
  }

  // ============================================
  // TEAMS - OVERVIEW (Mis Equipos)
  // ============================================
  async getTeamOverview(id: number): Promise<TeamOverview> {
    return this.request<TeamOverview>(`/api/teams/${id}/overview`);
  }

  // ============================================
  // CHAT
  // ============================================
  async sendChatMessage(data: ChatRequest): Promise<ChatResponse> {
    return this.request<ChatResponse>('/api/chat', {
      method: 'POST',
      body: JSON.stringify(data),
    });
  }

  // ============================================
  // REPORTS
  // ============================================
  async getOverviewReport(): Promise<OverviewReport> {
    return this.request<OverviewReport>('/api/reports/overview');
  }

  async getEloRanking(): Promise<EloRankingReport> {
    return this.request<EloRankingReport>('/api/reports/elo-ranking');
  }

  async getProbabilityAccuracy(): Promise<ProbabilityAccuracyReport> {
    return this.request<ProbabilityAccuracyReport>('/api/reports/probability-accuracy');
  }

  // ============================================
  // AUTH
  // ============================================
  async login(data: UserLogin): Promise<Token> {
    return this.request<Token>('/api/auth/login', {
      method: 'POST',
      body: JSON.stringify(data),
    });
  }

  async register(data: UserCreate): Promise<Token> {
    return this.request<Token>('/api/auth/register', {
      method: 'POST',
      body: JSON.stringify(data),
    });
  }

  async getMe(): Promise<{ user: UserResponse }> {
    return this.request<{ user: UserResponse }>('/api/auth/me');
  }

  async updateProfile(data: { nombre_usuario?: string; correo?: string }): Promise<{ user: UserResponse }> {
    return this.request<{ user: UserResponse }>('/api/auth/me', {
      method: 'PATCH',
      body: JSON.stringify(data),
    });
  }

  async changePassword(data: { current_password: string; new_password: string }): Promise<void> {
    await this.request<void>('/api/auth/change-password', {
      method: 'POST',
      body: JSON.stringify(data),
    });
  }

  async deleteAccount(): Promise<void> {
    await this.request<void>('/api/auth/me', {
      method: 'DELETE',
    });
  }

  async logout(): Promise<void> {
    await this.request<void>('/api/auth/logout', {
      method: 'POST',
    });
  }

  // ============================================
  // SYNC
  // ============================================
  async syncToday(fecha?: string): Promise<SyncResponse> {
    return this.request<SyncResponse>('/api/sync/today', {
      method: 'POST',
      body: JSON.stringify(fecha ? { fecha } : {}),
    });
  }

  async syncLive(fecha?: string): Promise<SyncResponse> {
    return this.request<SyncResponse>('/api/sync/live', {
      method: 'POST',
      body: JSON.stringify(fecha ? { fecha } : {}),
    });
  }

  // ============================================
  // ADMIN PANEL
  // ============================================
  async getAdminSummary(): Promise<AdminKPIResponse> {
    return this.request<AdminKPIResponse>('/api/admin/summary');
  }

  async getAdminSystemStatus(): Promise<AdminSystemStatusResponse> {
    return this.request<AdminSystemStatusResponse>('/api/admin/system/status');
  }

  async getAdminBackups(params?: { limit?: number; offset?: number }): Promise<AdminBackupListResponse> {
    const searchParams = new URLSearchParams();
    if (params) {
      Object.entries(params).forEach(([key, value]) => {
        if (value !== undefined) searchParams.set(key, String(value));
      });
    }
    const qs = searchParams.toString();
    return this.request<AdminBackupListResponse>(`/api/admin/backups${qs ? `?${qs}` : ''}`);
  }

  async createAdminBackup(): Promise<AdminBackupCreateResponse> {
    return this.request<AdminBackupCreateResponse>('/api/admin/backups', {
      method: 'POST',
    });
  }

  async deleteAdminBackup(filename: string): Promise<AdminMessageResponse> {
    return this.request<AdminMessageResponse>(
      `/api/admin/backups/${encodeURIComponent(filename)}`,
      { method: 'DELETE' }
    );
  }

  async downloadAdminBackup(filename: string): Promise<Blob> {
    const headers: HeadersInit = {};
    if (this.token) {
      headers['Authorization'] = `Bearer ${this.token}`;
    }
    const response = await fetch(
      `${API_URL}/api/admin/backups/${encodeURIComponent(filename)}/download`,
      { headers }
    );
    if (!response.ok) {
      const error = await response.json().catch(() => ({ detail: 'Error al descargar backup' }));
      throw new Error(error.detail || `HTTP ${response.status}`);
    }
    return response.blob();
  }

  async getAdminUsers(params?: {
    q?: string;
    rol?: string;
    activo?: boolean;
    limit?: number;
    offset?: number;
  }): Promise<AdminUserListResponse> {
    const searchParams = new URLSearchParams();
    if (params) {
      Object.entries(params).forEach(([key, value]) => {
        if (value !== undefined && value !== '') searchParams.set(key, String(value));
      });
    }
    const qs = searchParams.toString();
    return this.request<AdminUserListResponse>(`/api/admin/users${qs ? `?${qs}` : ''}`);
  }

  async updateAdminUser(id: number, data: AdminUserUpdate): Promise<AdminMessageResponse> {
    return this.request<AdminMessageResponse>(`/api/admin/users/${id}`, {
      method: 'PATCH',
      body: JSON.stringify(data),
    });
  }

  async deleteAdminUser(id: number): Promise<AdminMessageResponse> {
    return this.request<AdminMessageResponse>(`/api/admin/users/${id}`, {
      method: 'DELETE',
    });
  }

  async getAdminReports(params?: {
    estado?: string;
    tipo?: string;
    limit?: number;
    offset?: number;
  }): Promise<AdminReporteListResponse> {
    const searchParams = new URLSearchParams();
    if (params) {
      Object.entries(params).forEach(([key, value]) => {
        if (value !== undefined && value !== '') searchParams.set(key, String(value));
      });
    }
    const qs = searchParams.toString();
    return this.request<AdminReporteListResponse>(`/api/admin/reports${qs ? `?${qs}` : ''}`);
  }

  async updateAdminReport(id: number, data: AdminReporteUpdate): Promise<AdminMessageResponse> {
    return this.request<AdminMessageResponse>(`/api/admin/reports/${id}`, {
      method: 'PATCH',
      body: JSON.stringify(data),
    });
  }

  async getAdminSimulations(): Promise<AdminSimulationListResponse> {
    return this.request<AdminSimulationListResponse>('/api/admin/simulator');
  }

  async syncAdminPendingEnrichments(): Promise<AdminSyncResponse> {
    return this.request<AdminSyncResponse>('/api/admin/system/sync-pending-enrichments', {
      method: 'POST',
    });
  }

  async syncAdminDaily(): Promise<AdminSyncResponse> {
    return this.request<AdminSyncResponse>('/api/admin/system/sync-daily', {
      method: 'POST',
    });
  }

  async createReport(data: AdminReporteCreate): Promise<AdminReporte> {
    return this.request<AdminReporte>('/api/reports', {
      method: 'POST',
      body: JSON.stringify(data),
    });
  }

  async getMyReports(params?: { limit?: number; offset?: number }): Promise<ReporteMeList> {
    const searchParams = new URLSearchParams();
    if (params) {
      Object.entries(params).forEach(([key, value]) => {
        if (value !== undefined) searchParams.set(key, String(value));
      });
    }
    const qs = searchParams.toString();
    return this.request<ReporteMeList>(`/api/reports/me${qs ? `?${qs}` : ''}`);
  }

  // ============================================
  // SIMULATOR - contrato real /api/simulator (admin / dashboard)
  // ============================================
  async getSimulatorMatchStatus(matchId: number): Promise<BackendSimulatorStatusResponse> {
    return this.request<BackendSimulatorStatusResponse>(
      `/api/simulator/status?match_id=${matchId}`
    );
  }

  async startSimulatorMatch(data: {
    match_id?: number;
    auto_play?: boolean;
    interval_seconds?: number;
  }): Promise<BackendSimulatorActionResponse> {
    return this.request<BackendSimulatorActionResponse>('/api/simulator/start', {
      method: 'POST',
      body: JSON.stringify(data),
    });
  }

  async tickSimulatorMatch(matchId: number, steps = 1): Promise<BackendSimulatorActionResponse> {
    return this.request<BackendSimulatorActionResponse>(`/api/simulator/${matchId}/tick`, {
      method: 'POST',
      body: JSON.stringify({ steps }),
    });
  }

  async stopSimulatorMatch(matchId: number): Promise<BackendSimulatorActionResponse> {
    return this.request<BackendSimulatorActionResponse>(`/api/simulator/${matchId}/stop`, {
      method: 'POST',
    });
  }

  async resetSimulatorMatch(matchId: number): Promise<BackendSimulatorActionResponse> {
    return this.request<BackendSimulatorActionResponse>(`/api/simulator/${matchId}/reset`, {
      method: 'POST',
    });
  }

  async injectSimulatorEvent(
    matchId: number,
    data: { tipo: 'gol' | 'tarjeta_amarilla' | 'tarjeta_roja'; origen: 'local' | 'visitante'; minuto?: number }
  ): Promise<BackendSimulatorActionResponse> {
    return this.request<BackendSimulatorActionResponse>(`/api/simulator/${matchId}/event`, {
      method: 'POST',
      body: JSON.stringify(data),
    });
  }

  async halftimeSimulatorMatch(matchId: number): Promise<BackendSimulatorActionResponse> {
    return this.request<BackendSimulatorActionResponse>(`/api/simulator/${matchId}/halftime`, {
      method: 'POST',
    });
  }

  async finishSimulatorMatch(matchId: number): Promise<BackendSimulatorActionResponse> {
    return this.request<BackendSimulatorActionResponse>(`/api/simulator/${matchId}/finish`, {
      method: 'POST',
    });
  }

  async updateSimulatorStats(
    matchId: number,
    data: BackendStatsUpdate
  ): Promise<BackendStatsUpdateResponse> {
    return this.request<BackendStatsUpdateResponse>(`/api/simulator/${matchId}/stats`, {
      method: 'PATCH',
      body: JSON.stringify(data),
    });
  }

  async generateRandomSimulatorLineups(matchId: number): Promise<BackendLineupsResponse> {
    return this.request<BackendLineupsResponse>(
      `/api/simulator/${matchId}/lineups/random`,
      { method: 'POST' }
    );
  }

  // ============================================
  // WEBSOCKET
  // ============================================
  private connectWebSocket(
    key: string,
    url: string,
    label: string,
    onMessage: (msg: WSMessage) => void,
    onError?: (err: Event) => void,
    onClose?: () => void,
    onOpen?: () => void
  ): Promise<WebSocket> {
    // Un único socket por key: los remontajes (React StrictMode), la navegación
    // entre páginas o un segundo suscriptor sólo reemplazan los handlers.
    this.wsHandlers.set(key, { onMessage, onError, onClose, onOpen });

    const existing = this.wsConnections.get(key);
    if (
      existing &&
      (existing.readyState === WebSocket.OPEN || existing.readyState === WebSocket.CONNECTING)
    ) {
      if (existing.readyState === WebSocket.OPEN) {
        // Avisar al nuevo suscriptor sin recrear la conexión ya abierta.
        queueMicrotask(() => {
          if (
            this.wsConnections.get(key) === existing &&
            existing.readyState === WebSocket.OPEN
          ) {
            this.wsHandlers.get(key)?.onOpen?.();
          }
        });
      }
      return this.wsConnectPromises.get(key) ?? Promise.resolve(existing);
    }

    // Socket previo en CLOSING/CLOSED: descartarlo antes de crear uno nuevo.
    this.wsConnections.delete(key);
    this.wsConnectPromises.delete(key);

    const connectPromise = new Promise<WebSocket>((resolve, reject) => {
      const ws = new WebSocket(url);
      // Registrar de inmediato para poder cancelar aunque esté CONNECTING.
      this.wsConnections.set(key, ws);

      ws.onopen = () => {
        // Si se pidió cancelar mientras conectaba, cerrar silenciosamente.
        if (this.cancelledSockets.has(ws)) {
          ws.close();
          return;
        }
        console.log(`[WS] Connected to ${label}`);
        this.wsConnections.set(key, ws);
        this.wsHandlers.get(key)?.onOpen?.();
        resolve(ws);
      };

      ws.onmessage = (event) => {
        if (this.cancelledSockets.has(ws)) return;
        const handlers = this.wsHandlers.get(key);
        if (!handlers) return;
        try {
          const data = JSON.parse(event.data) as WSMessage;
          handlers.onMessage(data);
        } catch (e) {
          console.error('[WS] Parse error:', e);
        }
      };

      ws.onerror = (err) => {
        // Un socket cancelado no debe loguear errores ni rechazar la promesa.
        if (this.cancelledSockets.has(ws)) return;
        console.error('[WS] Error:', err);
        this.wsHandlers.get(key)?.onError?.(err);
        if (ws.readyState !== WebSocket.OPEN) {
          if (this.wsConnections.get(key) === ws) {
            this.wsConnections.delete(key);
          }
          if (this.wsConnectPromises.get(key) === connectPromise) {
            this.wsConnectPromises.delete(key);
          }
          reject(err);
        }
      };

      ws.onclose = () => {
        if (this.wsConnections.get(key) === ws) {
          this.wsConnections.delete(key);
        }
        if (this.wsConnectPromises.get(key) === connectPromise) {
          this.wsConnectPromises.delete(key);
        }
        if (this.cancelledSockets.has(ws)) return;
        console.log(`[WS] Disconnected from ${label}`);
        this.wsHandlers.get(key)?.onClose?.();
      };
    });

    this.wsConnectPromises.set(key, connectPromise);
    return connectPromise;
  }

  connectLiveWS(
    onMessage: (msg: WSMessage) => void,
    onError?: (err: Event) => void,
    onClose?: () => void,
    onOpen?: () => void
  ): Promise<WebSocket> {
    return this.connectWebSocket(
      'live',
      `${WS_URL}/ws/live`,
      '/ws/live',
      onMessage,
      onError,
      onClose,
      onOpen
    );
  }

  connectMatchWS(
    idPartido: number,
    onMessage: (msg: WSMessage) => void,
    onError?: (err: Event) => void,
    onClose?: () => void,
    onOpen?: () => void
  ): Promise<WebSocket> {
    return this.connectWebSocket(
      `match-${idPartido}`,
      `${WS_URL}/ws/matches/${idPartido}`,
      `/ws/matches/${idPartido}`,
      onMessage,
      onError,
      onClose,
      onOpen
    );
  }

  private closeOrCancelSocket(ws: WebSocket) {
    if (ws.readyState === WebSocket.CONNECTING) {
      // Cerrar un socket en CONNECTING dispara onerror ("closed before the
      // connection is established"). Se marca y se cierra silenciosamente en onopen.
      this.cancelledSockets.add(ws);
    } else {
      ws.close();
    }
  }

  detachWS(key: string) {
    // Deja de entregar mensajes al suscriptor actual sin cerrar el socket.
    // Permite reutilizarlo en un remontaje inmediato (React StrictMode).
    this.wsHandlers.delete(key);
  }

  disconnectWS(key: string) {
    const ws = this.wsConnections.get(key);
    if (ws) {
      this.closeOrCancelSocket(ws);
      this.wsConnections.delete(key);
      this.wsHandlers.delete(key);
    }
    // Also cancel any pending connection
    this.wsConnectPromises.delete(key);
  }

  disconnectAllWS() {
    this.wsConnections.forEach((ws) => this.closeOrCancelSocket(ws));
    this.wsConnections.clear();
    this.wsHandlers.clear();
    this.wsConnectPromises.clear();
  }

  getWSConnection(key: string): WebSocket | undefined {
    return this.wsConnections.get(key);
  }

  isWSConnected(key: string): boolean {
    const ws = this.wsConnections.get(key);
    return ws !== undefined && ws.readyState === WebSocket.OPEN;
  }
}

export const api = new ApiClient();