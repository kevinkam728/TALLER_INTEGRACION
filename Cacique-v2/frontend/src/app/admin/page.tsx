'use client';

import { useState } from 'react';
import Link from 'next/link';
import { useAuth } from '@/lib/auth-context';
import { cn } from '@/lib/utils';
import { Skeleton } from '@/components/ui/skeleton';
import type { AdminSection } from '@/components/admin/admin-utils';
import { AdminOverviewTab } from '@/components/admin/AdminOverviewTab';
import { AdminSimulatorTab } from '@/components/admin/AdminSimulatorTab';
import { AdminModerationTab } from '@/components/admin/AdminModerationTab';
import { AdminBackupsTab } from '@/components/admin/AdminBackupsTab';
import { AdminUsersTab } from '@/components/admin/AdminUsersTab';
import { AdminSystemTab } from '@/components/admin/AdminSystemTab';
import {
  ArrowLeft,
  DatabaseBackup,
  Flag,
  LayoutDashboard,
  Settings,
  ShieldOff,
  Users,
  Zap,
} from 'lucide-react';

const SECTIONS = [
  { id: 'resumen', label: 'Resumen', icon: LayoutDashboard },
  { id: 'simulador', label: 'Simulador Eventos', icon: Zap },
  { id: 'moderacion', label: 'Moderación', icon: Flag },
  { id: 'backups', label: 'Backups', icon: DatabaseBackup },
  { id: 'usuarios', label: 'Usuarios', icon: Users },
  { id: 'sistema', label: 'Sistema', icon: Settings },
] as const satisfies ReadonlyArray<{
  id: AdminSection;
  label: string;
  icon: typeof LayoutDashboard;
}>;

export default function AdminPage() {
  const { user, isAuthenticated, isLoading } = useAuth();
  const [section, setSection] = useState<AdminSection>('resumen');

  if (isLoading) {
    return (
      <div className="p-4 lg:p-6 space-y-6">
        <div className="space-y-2">
          <Skeleton className="h-3 w-28" />
          <Skeleton className="h-8 w-56" />
        </div>
        <Skeleton className="h-10 w-full" />
        <div className="grid grid-cols-2 lg:grid-cols-4 gap-px">
          {[0, 1, 2, 3].map((i) => (
            <Skeleton key={i} className="h-28 w-full" />
          ))}
        </div>
        <Skeleton className="h-72 w-full" />
      </div>
    );
  }

  if (!isAuthenticated || !user?.es_admin) {
    return (
      <div className="p-4 lg:p-6 flex items-center justify-center min-h-[70vh]">
        <div className="w-full max-w-md bg-slate-950/65 backdrop-blur-md border border-white/[0.08] rounded-xl px-6 py-8 text-center space-y-4">
          <ShieldOff
            className="mx-auto h-7 w-7 text-slate-400"
            strokeWidth={1.5}
            aria-hidden="true"
          />
          <div>
            <h1 className="text-2xl font-semibold tracking-tight text-white">
              Solo administradores
            </h1>
            <p className="text-sm text-slate-300 mt-2">
              Necesitás una cuenta con rol de administrador para acceder al panel de control.
            </p>
          </div>
          <Link
            href="/"
            className="inline-flex items-center gap-2 text-sm font-medium text-emerald-400 hover:text-emerald-300 transition-colors"
          >
            <ArrowLeft className="w-4 h-4" strokeWidth={1.5} aria-hidden="true" />
            Volver al inicio
          </Link>
        </div>
      </div>
    );
  }

  return (
    <div className="p-4 lg:p-6 space-y-6">
      <div className="flex flex-col gap-3 sm:flex-row sm:items-end sm:justify-between">
        <div className="min-w-0">
          <p className="text-[11px] uppercase tracking-[0.16em] text-slate-400">
            Panel de control
          </p>
          <h1 className="text-3xl font-semibold tracking-tight text-white mt-1">
            Administración
          </h1>
        </div>
        <p
          className="inline-flex max-w-full items-center gap-2 self-start sm:self-auto text-[11px] uppercase tracking-[0.16em] text-slate-300"
          title={`Admin: ${user.nombre_usuario}`}
        >
          <span className="h-1.5 w-1.5 rounded-full bg-emerald-500 flex-shrink-0" aria-hidden="true" />
          <span className="truncate">Admin · {user.nombre_usuario}</span>
        </p>
      </div>

      <div className="space-y-6">
        <nav
          className="flex items-center gap-5 overflow-x-auto whitespace-nowrap border-b border-slate-800"
          aria-label="Secciones del panel"
        >
          <span className="text-[11px] uppercase tracking-[0.16em] text-slate-400 whitespace-nowrap shrink-0 pb-2.5">
            Secciones
          </span>
          {SECTIONS.map((item) => {
            const active = section === item.id;
            return (
              <button
                key={item.id}
                type="button"
                onClick={() => setSection(item.id)}
                aria-current={active ? 'page' : undefined}
                className={cn(
                  'flex items-center gap-2 whitespace-nowrap shrink-0 border-b-2 pb-2.5 text-sm font-medium transition-colors -mb-px focus-visible:outline-none focus-visible:ring-1 focus-visible:ring-emerald-500 focus-visible:ring-offset-2 focus-visible:ring-offset-slate-950',
                  active
                    ? 'border-emerald-500 text-white'
                    : 'border-transparent text-slate-400 hover:text-white'
                )}
              >
                <item.icon
                  className="w-4 h-4 flex-shrink-0"
                  strokeWidth={1.5}
                  aria-hidden="true"
                />
                <span className="shrink-0">{item.label}</span>
              </button>
            );
          })}
        </nav>

        <section className="min-w-0" aria-label="Contenido de la sección">
          {section === 'resumen' && <AdminOverviewTab onNavigate={setSection} />}
          {section === 'simulador' && <AdminSimulatorTab />}
          {section === 'moderacion' && <AdminModerationTab />}
          {section === 'backups' && <AdminBackupsTab />}
          {section === 'usuarios' && <AdminUsersTab />}
          {section === 'sistema' && <AdminSystemTab />}
        </section>
      </div>
    </div>
  );
}
