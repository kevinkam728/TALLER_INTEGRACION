'use client';

import type {
  AdminBackupFileInfo,
  AdminSubsystemStatus,
  AdminSystemStatusResponse,
} from '@/lib/types';
import { cn, formatDateTime } from '@/lib/utils';
import { humanizeAdminDetail } from '@/components/admin/admin-utils';
import { ShieldCheck } from 'lucide-react';

const SUBSYSTEM_LABELS: Record<string, string> = {
  espn_api: 'API Externa (ESPN)',
  probabilistic_engine: 'Motor Probabilístico',
  websocket_server: 'WebSocket Server',
  telegram_bot: 'Telegram Bot',
  chatbot_rag: 'Chatbot RAG',
  apscheduler: 'Workers APScheduler',
};

const SUBSYSTEM_ORDER = Object.keys(SUBSYSTEM_LABELS);

function toneForSubsystem(sub?: AdminSubsystemStatus) {
  if (!sub) {
    return { dot: 'bg-slate-500', label: 'Sin datos', text: 'text-slate-400' };
  }
  const detalle = sub.detalle.toLowerCase();
  const sinConfigurar = detalle.includes('no configurado') || detalle.includes('false');
  if (!sub.disponible) {
    return sinConfigurar
      ? { dot: 'bg-slate-500', label: 'No configurado', text: 'text-slate-400' }
      : { dot: 'bg-red-500', label: 'Error', text: 'text-red-400' };
  }
  if (sinConfigurar) {
    return { dot: 'bg-amber-500', label: 'Atención', text: 'text-amber-400' };
  }
  return { dot: 'bg-emerald-400', label: 'Activo', text: 'text-emerald-400' };
}

interface Props {
  system: AdminSystemStatusResponse | null;
  lastBackup: AdminBackupFileInfo | null;
}

export function AdminOverviewSystemStatus({ system, lastBackup }: Props) {
  return (
    <div className="min-w-0 bg-slate-950/65 backdrop-blur-md border border-white/[0.08] rounded-xl">
      <div className="flex items-center justify-between gap-2 px-5 py-4 border-b border-slate-800">
        <p className="text-[11px] uppercase tracking-[0.16em] text-slate-400">
          Estado del sistema
        </p>
        <ShieldCheck
          className="w-4 h-4 text-slate-400 flex-shrink-0"
          strokeWidth={1.5}
          aria-hidden="true"
        />
      </div>
      <div className="divide-y divide-slate-800">
        {SUBSYSTEM_ORDER.map((key) => {
          const sub = system?.subsistemas.find((s) => s.nombre === key);
          const tone = toneForSubsystem(sub);
          const detail = humanizeAdminDetail(sub?.detalle);
          return (
            <div
              key={key}
              className="flex items-start justify-between gap-3 min-w-0 px-5 py-3"
            >
              <div className="flex items-start gap-2.5 min-w-0">
                <span
                  className={cn('mt-1.5 h-1.5 w-1.5 rounded-full flex-shrink-0', tone.dot)}
                  aria-hidden="true"
                />
                <div className="min-w-0">
                  <p className="text-sm font-medium text-white">
                    {SUBSYSTEM_LABELS[key]}
                  </p>
                  <p className="text-xs text-slate-400 truncate" title={detail}>
                    {detail}
                  </p>
                </div>
              </div>
              <span
                className={cn(
                  'flex-shrink-0 text-[11px] font-medium uppercase tracking-[0.1em] whitespace-nowrap',
                  tone.text
                )}
              >
                {tone.label}
              </span>
            </div>
          );
        })}
        {lastBackup && (
          <p className="text-[11px] text-slate-400 px-5 py-3">
            Último backup: {formatDateTime(lastBackup.fecha)}
          </p>
        )}
      </div>
    </div>
  );
}
