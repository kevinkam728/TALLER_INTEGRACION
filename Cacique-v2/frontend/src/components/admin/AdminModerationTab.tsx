'use client';

import { useCallback, useEffect, useRef, useState } from 'react';
import { api } from '@/lib/api';
import type { AdminReporteListResponse } from '@/lib/types';
import { Skeleton } from '@/components/ui/skeleton';
import { Button } from '@/components/ui/button';
import { getErrorMessage } from '@/components/admin/admin-utils';
import { AdminFeedbackBanner } from '@/components/admin/AdminFeedbackBanner';
import { AdminModerationFilters } from '@/components/admin/AdminModerationFilters';
import { AdminReportsTable } from '@/components/admin/AdminReportsTable';
import { AdminPagination } from '@/components/admin/AdminPagination';
import { Inbox, RefreshCw } from 'lucide-react';

const PAGE_SIZE = 25;

export function AdminModerationTab() {
  const [estadoFilter, setEstadoFilter] = useState('');
  const [tipoFilter, setTipoFilter] = useState('');
  const [offset, setOffset] = useState(0);
  const [data, setData] = useState<AdminReporteListResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [feedback, setFeedback] = useState<{ type: 'ok' | 'error'; text: string } | null>(null);
  const requestSeq = useRef(0);

  const load = useCallback(
    async (silent = false) => {
      const seq = ++requestSeq.current;
      if (!silent) setLoading(true);
      try {
        const result = await api.getAdminReports({
          estado: estadoFilter || undefined,
          tipo: tipoFilter || undefined,
          limit: PAGE_SIZE,
          offset,
        });
        if (seq !== requestSeq.current) return;
        setData(result);
        setError(null);
      } catch (err) {
        if (seq !== requestSeq.current) return;
        const message = getErrorMessage(err, 'No se pudieron cargar los reportes');
        if (silent) setFeedback({ type: 'error', text: message });
        else setError(message);
      } finally {
        if (seq === requestSeq.current) setLoading(false);
      }
    },
    [estadoFilter, tipoFilter, offset]
  );

  useEffect(() => {
    void Promise.resolve().then(() => load());
  }, [load]);

  const handleEstadoChange = (value: string) => {
    setEstadoFilter(value);
    setOffset(0);
    setFeedback(null);
  };

  const handleTipoChange = (value: string) => {
    setTipoFilter(value);
    setOffset(0);
    setFeedback(null);
  };

  const clearFilters = () => {
    setEstadoFilter('');
    setTipoFilter('');
    setOffset(0);
    setFeedback(null);
  };

  const handleReportSaved = () => {
    // Refresca la lista y los contadores de estado automáticamente
    void load(true);
  };

  const handleReportFeedback = (type: 'ok' | 'error', text: string) => {
    setFeedback({ type, text });
  };

  const hasFilters = estadoFilter !== '' || tipoFilter !== '';
  const counts = data?.conteo_por_estado ?? {};

  return (
    <div className="space-y-4">
      <AdminModerationFilters
        estado={estadoFilter}
        tipo={tipoFilter}
        counts={counts}
        total={data?.total ?? 0}
        loading={loading}
        onEstadoChange={handleEstadoChange}
        onTipoChange={handleTipoChange}
        onRefresh={() => void load()}
      />

      {feedback && <AdminFeedbackBanner type={feedback.type}>{feedback.text}</AdminFeedbackBanner>}

      {loading && !data ? (
        <div className="space-y-3">
          {[0, 1, 2].map((i) => (
            <Skeleton key={i} className="h-44 w-full" />
          ))}
        </div>
      ) : error && !data ? (
        <div className="bg-slate-950/65 backdrop-blur-md border border-white/[0.08] rounded-xl py-10 px-4 text-center space-y-3">
          <p className="text-sm text-red-400">{error}</p>
          <button
            type="button"
            onClick={() => void load()}
            className="inline-flex items-center gap-2 text-sm text-emerald-400 hover:text-emerald-300 transition-colors"
          >
            <RefreshCw className="w-4 h-4" strokeWidth={1.5} aria-hidden="true" /> Reintentar
          </button>
        </div>
      ) : loading && data ? (
        <div className="space-y-3">
          {[0, 1].map((i) => (
            <Skeleton key={i} className="h-40 w-full" />
          ))}
        </div>
      ) : data && data.reportes.length > 0 ? (
        <>
          {error && <p className="text-xs text-red-400">{error}</p>}
          <AdminReportsTable
            reportes={data.reportes}
            disabled={loading}
            onReportSaved={handleReportSaved}
            onReportFeedback={handleReportFeedback}
          />
          <AdminPagination
            total={data.total}
            limit={PAGE_SIZE}
            offset={offset}
            onOffsetChange={setOffset}
            disabled={loading}
          />
        </>
      ) : (
        <div className="bg-slate-950/65 backdrop-blur-md border border-white/[0.08] rounded-xl py-12 px-4 text-center">
          <Inbox
            className="mx-auto w-6 h-6 text-slate-400"
            strokeWidth={1.5}
            aria-hidden="true"
          />
          <div className="mt-3">
            <p className="text-sm font-medium text-white">No hay reportes para mostrar</p>
            <p className="text-xs text-slate-400 mt-1">
              {hasFilters
                ? 'Probá cambiando los filtros de estado o tipo.'
                : 'Todavía no se recibieron reportes de moderación.'}
            </p>
          </div>
          {hasFilters && (
            <Button variant="outline" size="sm" onClick={clearFilters} className="mt-4">
              Limpiar filtros
            </Button>
          )}
        </div>
      )}
    </div>
  );
}
