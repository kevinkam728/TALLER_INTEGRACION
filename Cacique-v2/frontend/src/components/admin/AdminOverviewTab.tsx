'use client';

import { useCallback, useEffect, useState } from 'react';
import { api } from '@/lib/api';
import type { AdminKPIResponse, AdminSystemStatusResponse } from '@/lib/types';
import { Skeleton } from '@/components/ui/skeleton';
import { formatBytes, getErrorMessage, type AdminSection } from '@/components/admin/admin-utils';
import { AdminOverviewKpis } from '@/components/admin/AdminOverviewKpis';
import { AdminOverviewQuickActions } from '@/components/admin/AdminOverviewQuickActions';
import { AdminOverviewSystemStatus } from '@/components/admin/AdminOverviewSystemStatus';
import { RefreshCw } from 'lucide-react';

interface Props {
  onNavigate: (section: AdminSection) => void;
}

export function AdminOverviewTab({ onNavigate }: Props) {
  const [summary, setSummary] = useState<AdminKPIResponse | null>(null);
  const [system, setSystem] = useState<AdminSystemStatusResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [backupLoading, setBackupLoading] = useState(false);
  const [feedback, setFeedback] = useState<{ type: 'ok' | 'error'; text: string } | null>(null);

  const load = useCallback(async (silent = false) => {
    if (!silent) setLoading(true);
    try {
      setError(null);
      const [kpiData, statusData] = await Promise.all([
        api.getAdminSummary(),
        api.getAdminSystemStatus(),
      ]);
      setSummary(kpiData);
      setSystem(statusData);
    } catch (err) {
      setError(getErrorMessage(err, 'No se pudo cargar el resumen'));
    } finally {
      if (!silent) setLoading(false);
    }
  }, []);

  useEffect(() => {
    void Promise.resolve().then(() => load());
  }, [load]);

  const handleQuickBackup = async () => {
    setBackupLoading(true);
    setFeedback(null);
    try {
      const result = await api.createAdminBackup();
      setFeedback({
        type: 'ok',
        text: `${result.mensaje}: ${result.archivo} (${formatBytes(result.tamano_bytes)})`,
      });
      await load(true);
    } catch (err) {
      setFeedback({ type: 'error', text: getErrorMessage(err, 'No se pudo crear el backup') });
    } finally {
      setBackupLoading(false);
    }
  };

  if (loading) {
    return (
      <div className="space-y-6">
        <div className="grid grid-cols-2 lg:grid-cols-4 gap-px rounded-lg overflow-hidden">
          {[0, 1, 2, 3].map((i) => (
            <Skeleton key={i} className="h-28 w-full" />
          ))}
        </div>
        <div className="grid gap-6 lg:grid-cols-2">
          <Skeleton className="h-80 w-full" />
          <Skeleton className="h-80 w-full" />
        </div>
      </div>
    );
  }

  if (error || !summary) {
    return (
      <div className="bg-slate-950/65 backdrop-blur-md border border-white/[0.08] rounded-xl py-10 px-4 text-center space-y-3">
        <p className="text-sm text-red-400">{error || 'Sin datos de resumen'}</p>
        <button
          type="button"
          onClick={() => void load()}
          className="inline-flex items-center gap-2 text-sm text-emerald-400 hover:text-emerald-300 transition-colors"
        >
          <RefreshCw className="w-4 h-4" strokeWidth={1.5} aria-hidden="true" /> Reintentar
        </button>
      </div>
    );
  }

  return (
    <div className="space-y-6">
      <AdminOverviewKpis summary={summary} />
      <div className="grid gap-6 lg:grid-cols-2">
        <AdminOverviewQuickActions
          onNavigate={onNavigate}
          backupLoading={backupLoading}
          feedback={feedback}
          onQuickBackup={() => void handleQuickBackup()}
        />
        <AdminOverviewSystemStatus system={system} lastBackup={summary.ultimo_backup} />
      </div>
    </div>
  );
}
