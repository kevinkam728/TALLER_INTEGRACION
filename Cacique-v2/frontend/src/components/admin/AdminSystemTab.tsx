'use client';

import { useCallback, useEffect, useState } from 'react';
import { api } from '@/lib/api';
import type {
  AdminKPIResponse,
  AdminSystemStatusResponse,
} from '@/lib/types';
import { Skeleton } from '@/components/ui/skeleton';
import { getErrorMessage } from '@/components/admin/admin-utils';
import {
  AdminSystemSyncCard,
  type SyncAction,
  type SyncFeedback,
} from '@/components/admin/AdminSystemSyncCard';
import { AdminSystemMetricsCard } from '@/components/admin/AdminSystemMetricsCard';
import { AdminSystemSchedulerCard } from '@/components/admin/AdminSystemSchedulerCard';
import { AdminSystemFlagsCard } from '@/components/admin/AdminSystemFlagsCard';
import { RefreshCw } from 'lucide-react';

export function AdminSystemTab() {
  const [system, setSystem] = useState<AdminSystemStatusResponse | null>(null);
  const [summary, setSummary] = useState<AdminKPIResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [action, setAction] = useState<SyncAction | null>(null);
  const [feedback, setFeedback] = useState<SyncFeedback | null>(null);

  const load = useCallback(async (silent = false) => {
    if (!silent) setLoading(true);
    try {
      const [statusData, summaryData] = await Promise.all([
        api.getAdminSystemStatus(),
        api.getAdminSummary(),
      ]);
      setSystem(statusData);
      setSummary(summaryData);
      setError(null);
    } catch (err) {
      if (silent) {
        setFeedback({ type: 'error', text: getErrorMessage(err, 'No se pudo refrescar el estado') });
      } else {
        setError(getErrorMessage(err, 'No se pudo cargar el estado del sistema'));
      }
    } finally {
      if (!silent) setLoading(false);
    }
  }, []);

  useEffect(() => {
    void Promise.resolve().then(() => load());
  }, [load]);

  const runSync = async (kind: SyncAction) => {
    setAction(kind);
    setFeedback(null);
    try {
      const result =
        kind === 'pending'
          ? await api.syncAdminPendingEnrichments()
          : await api.syncAdminDaily();
      setFeedback({ type: 'ok', result });
      await load(true);
    } catch (err) {
      setFeedback({
        type: 'error',
        text: getErrorMessage(err, 'No se pudo ejecutar la sincronización'),
      });
    } finally {
      setAction(null);
    }
  };

  if (loading && !system) {
    return (
      <div className="space-y-4">
        <Skeleton className="h-32 w-full" />
        <Skeleton className="h-56 w-full" />
        <div className="grid gap-6 lg:grid-cols-2">
          <Skeleton className="h-64 w-full" />
          <Skeleton className="h-64 w-full" />
        </div>
      </div>
    );
  }

  if (error || !system || !summary) {
    return (
      <div className="bg-slate-950/65 backdrop-blur-md border border-white/[0.08] rounded-xl py-10 px-4 text-center space-y-3">
        <p className="text-sm text-red-400">{error || 'Sin datos del sistema'}</p>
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

  const apscheduler = system.subsistemas.find((s) => s.nombre === 'apscheduler');

  return (
    <div className="space-y-4">
      <AdminSystemSyncCard
        loading={loading}
        action={action}
        feedback={feedback}
        onRefresh={() => void load()}
        onRun={(kind) => void runSync(kind)}
      />
      <AdminSystemMetricsCard summary={summary} system={system} />
      <div className="grid gap-6 lg:grid-cols-2">
        <AdminSystemSchedulerCard subsystem={apscheduler} />
        <AdminSystemFlagsCard flags={system.flags_config} />
      </div>
    </div>
  );
}
