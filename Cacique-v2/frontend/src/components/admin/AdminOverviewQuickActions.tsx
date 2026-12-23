'use client';

import { cn } from '@/lib/utils';
import type { AdminSection } from '@/components/admin/admin-utils';
import { AdminFeedbackBanner } from '@/components/admin/AdminFeedbackBanner';
import { ArrowRight, DatabaseBackup, Flag, Users, Zap } from 'lucide-react';

interface Props {
  onNavigate: (section: AdminSection) => void;
  backupLoading: boolean;
  feedback: { type: 'ok' | 'error'; text: string } | null;
  onQuickBackup: () => void;
}

export function AdminOverviewQuickActions({
  onNavigate,
  backupLoading,
  feedback,
  onQuickBackup,
}: Props) {
  const actions = [
    {
      title: 'Simular evento en partido',
      description: 'Abrir la tab Simulador Eventos',
      icon: Zap,
      onClick: () => onNavigate('simulador'),
      loading: false,
    },
    {
      title: 'Crear backup manual',
      description: 'Ejecutar pg_dump real y refrescar KPIs',
      icon: DatabaseBackup,
      onClick: onQuickBackup,
      loading: backupLoading,
    },
    {
      title: 'Revisar reportes',
      description: 'Abrir moderación de reportes',
      icon: Flag,
      onClick: () => onNavigate('moderacion'),
      loading: false,
    },
    {
      title: 'Gestionar usuarios',
      description: 'Administrar cuentas, roles y bloqueos',
      icon: Users,
      onClick: () => onNavigate('usuarios'),
      loading: false,
    },
  ];

  return (
    <div className="min-w-0 bg-slate-950/65 backdrop-blur-md border border-white/[0.08] rounded-xl">
      <div className="divide-y divide-slate-800">
        <div className="px-5 py-4">
          <p className="text-[11px] uppercase tracking-[0.16em] text-slate-400">
            Acciones rápidas
          </p>
        </div>
        {actions.map((action) => (
          <button
            key={action.title}
            type="button"
            onClick={action.onClick}
            disabled={action.loading}
            className="group w-full flex items-center gap-3 px-5 py-3.5 text-left transition-colors hover:bg-slate-800/70 disabled:opacity-60 disabled:cursor-wait focus-visible:outline-none focus-visible:bg-slate-800/70"
          >
            <action.icon
              className={cn(
                'w-4 h-4 flex-shrink-0 text-emerald-400',
                action.loading && 'animate-spin'
              )}
              strokeWidth={1.5}
              aria-hidden="true"
            />
            <span className="min-w-0 flex-1">
              <span className="block text-sm font-medium text-white truncate">
                {action.title}
              </span>
              <span className="block text-xs text-slate-400 truncate mt-0.5">
                {action.description}
              </span>
            </span>
            <ArrowRight
              className="w-4 h-4 flex-shrink-0 text-slate-400 transition-colors group-hover:text-emerald-400"
              strokeWidth={1.5}
              aria-hidden="true"
            />
          </button>
        ))}
        {feedback && (
          <div className="px-5 py-3.5">
            <AdminFeedbackBanner type={feedback.type}>{feedback.text}</AdminFeedbackBanner>
          </div>
        )}
      </div>
    </div>
  );
}
