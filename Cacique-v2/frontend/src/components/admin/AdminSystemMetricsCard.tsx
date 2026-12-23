'use client';

import type { AdminKPIResponse, AdminSystemStatusResponse } from '@/lib/types';

const STATUS_ORDER: string[] = [
  'programado',
  'en_juego',
  'medio_tiempo',
  'finalizado',
  'postergado',
  'cancelado',
];

const STATUS_LABELS: Record<string, string> = {
  programado: 'Programado',
  en_juego: 'En juego',
  medio_tiempo: 'Medio tiempo',
  finalizado: 'Finalizado',
  postergado: 'Postergado',
  cancelado: 'Cancelado',
};

interface Props {
  summary: AdminKPIResponse;
  system: AdminSystemStatusResponse;
}

export function AdminSystemMetricsCard({ summary, system }: Props) {
  const wsSub = system.subsistemas.find((s) => s.nombre === 'websocket_server');
  const wsMatch = wsSub?.detalle.match(/(\d+)\s+conexiones en vivo/i);
  const wsConnections = wsMatch ? Number(wsMatch[1]) : null;

  const tiles = [
    {
      label: 'Backlog de enriquecimiento',
      value: system.backlog_enriquecimiento.toLocaleString('es-AR'),
      hint: 'Partidos pendientes',
    },
    {
      label: 'Suscripciones Telegram',
      value: system.suscripciones_telegram.toLocaleString('es-AR'),
      hint: 'Suscripciones registradas',
    },
    {
      label: 'Eventos recientes (24 h)',
      value: summary.eventos_recientes_24h.toLocaleString('es-AR'),
      hint: 'Eventos registrados en 24 h',
    },
    {
      label: 'Conexiones WebSocket',
      value: wsConnections !== null ? wsConnections.toLocaleString('es-AR') : '—',
      hint: wsSub?.detalle || 'Sin detalle reportado',
    },
  ];

  const extraStatuses = Object.entries(system.partidos_por_estado).filter(
    ([estado]) => !STATUS_ORDER.includes(estado)
  );

  return (
    <div className="min-w-0 bg-slate-950/65 backdrop-blur-md border border-white/[0.08] rounded-xl">
      <div className="px-5 py-4 border-b border-slate-800">
        <p className="text-[11px] uppercase tracking-[0.16em] text-slate-400">
          Métricas de base de datos
        </p>
        <p className="text-xs text-slate-400 mt-1">
          Conteos reales reportados por el backend.
        </p>
      </div>
      <div className="px-5 py-4 space-y-5">
        <div className="grid grid-cols-2 lg:grid-cols-4 border border-slate-800 rounded-md divide-y lg:divide-y-0 lg:divide-x divide-slate-800">
          {tiles.map((tile) => (
            <div key={tile.label} className="px-4 py-3.5 min-w-0">
              <p className="text-[11px] uppercase tracking-[0.16em] text-slate-400 truncate">
                {tile.label}
              </p>
              <p className="text-3xl font-semibold tracking-tight text-white tabular-nums mt-1 truncate">
                {tile.value}
              </p>
              <p className="text-[11px] text-slate-400 mt-1 truncate" title={tile.hint}>
                {tile.hint}
              </p>
            </div>
          ))}
        </div>

        <div>
          <p className="text-[11px] uppercase tracking-[0.16em] text-slate-400 mb-2">
            Partidos por estado
          </p>
          <div className="grid grid-cols-2 gap-px sm:grid-cols-3 bg-slate-800 border border-slate-800 rounded-md overflow-hidden">
            {STATUS_ORDER.map((estado) => (
              <div
                key={estado}
                className="flex items-center justify-between gap-2 bg-slate-900 px-3 py-2 min-w-0"
              >
                <span className="text-xs text-slate-300 truncate">
                  {STATUS_LABELS[estado] ?? estado}
                </span>
                <span className="text-sm font-semibold text-white tabular-nums">
                  {(system.partidos_por_estado[estado] ?? 0).toLocaleString('es-AR')}
                </span>
              </div>
            ))}
            {extraStatuses.map(([estado, count]) => (
              <div
                key={`extra-${estado}`}
                className="flex items-center justify-between gap-2 bg-slate-900 px-3 py-2 min-w-0"
              >
                <span className="text-xs text-slate-300 truncate" title={estado}>
                  {estado}
                </span>
                <span className="text-sm font-semibold text-white tabular-nums">
                  {Number(count).toLocaleString('es-AR')}
                </span>
              </div>
            ))}
          </div>
        </div>
      </div>
    </div>
  );
}
