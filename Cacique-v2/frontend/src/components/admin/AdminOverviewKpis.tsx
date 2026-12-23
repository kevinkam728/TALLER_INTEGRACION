'use client';

import type { AdminKPIResponse } from '@/lib/types';
import { formatRelativeTime } from '@/lib/utils';
import { formatBytes } from '@/components/admin/admin-utils';
import { Activity, Calendar, DatabaseBackup, Users } from 'lucide-react';

export function AdminOverviewKpis({ summary }: { summary: AdminKPIResponse }) {
  const kpis = [
    {
      label: 'Usuarios totales',
      value: summary.usuarios_totales.toLocaleString('es-AR'),
      detail: `${summary.usuarios_activos} activos · ${summary.usuarios_admins} admins`,
      icon: Users,
    },
    {
      label: 'Partidos hoy',
      value: summary.partidos_hoy.toLocaleString('es-AR'),
      detail: `${summary.partidos_en_juego + summary.partidos_medio_tiempo} en vivo · ${summary.partidos_programado} programados`,
      icon: Calendar,
    },
    {
      label: 'Eventos recientes',
      value: summary.eventos_recientes_24h.toLocaleString('es-AR'),
      detail: 'Últimas 24 h',
      icon: Activity,
    },
    {
      label: 'Último backup',
      value: summary.ultimo_backup
        ? formatRelativeTime(summary.ultimo_backup.fecha)
        : 'Sin respaldos',
      detail: summary.ultimo_backup
        ? `${summary.ultimo_backup.nombre} · ${formatBytes(summary.ultimo_backup.tamano_bytes)}`
        : 'Aún no hay archivos de respaldo',
      icon: DatabaseBackup,
    },
  ];

  return (
    <div className="grid grid-cols-2 lg:grid-cols-4 bg-slate-950/65 backdrop-blur-md border border-white/[0.08] rounded-xl divide-y lg:divide-y-0 lg:divide-x divide-slate-800">
      {kpis.map((kpi) => (
        <div key={kpi.label} className="min-w-0 px-4 py-4 sm:px-5">
          <div className="flex items-center justify-between gap-2">
            <p className="text-[11px] uppercase tracking-[0.16em] text-slate-400 truncate">
              {kpi.label}
            </p>
            <kpi.icon
              className="w-4 h-4 text-slate-400 flex-shrink-0"
              strokeWidth={1.5}
              aria-hidden="true"
            />
          </div>
          <p
            className="text-4xl font-semibold tracking-tight tabular-nums text-white mt-2 truncate"
            title={String(kpi.value)}
          >
            {kpi.value}
          </p>
          <p
            className="text-xs text-slate-400 mt-1 truncate"
            title={kpi.detail}
          >
            {kpi.detail}
          </p>
        </div>
      ))}
    </div>
  );
}
