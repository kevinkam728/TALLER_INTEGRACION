'use client';

import { useCallback, useEffect, useState } from 'react';
import { api } from '@/lib/api';
import type { AdminBackupFileInfo, AdminBackupListResponse } from '@/lib/types';
import { Button } from '@/components/ui/button';
import { Skeleton } from '@/components/ui/skeleton';
import {
  formatBytes,
  getErrorMessage,
  triggerBlobDownload,
} from '@/components/admin/admin-utils';
import { AdminBackupsTable } from '@/components/admin/AdminBackupsTable';
import { AdminPagination } from '@/components/admin/AdminPagination';
import { AdminConfirmModal } from '@/components/admin/AdminConfirmModal';
import { AdminFeedbackBanner } from '@/components/admin/AdminFeedbackBanner';
import { DatabaseBackup, RefreshCw } from 'lucide-react';

const PAGE_SIZE = 15;

export function AdminBackupsTab() {
  const [offset, setOffset] = useState(0);
  const [data, setData] = useState<AdminBackupListResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [creating, setCreating] = useState(false);
  const [downloading, setDownloading] = useState<string | null>(null);
  const [deleting, setDeleting] = useState<string | null>(null);
  const [confirmTarget, setConfirmTarget] = useState<AdminBackupFileInfo | null>(null);
  const [feedback, setFeedback] = useState<{ type: 'ok' | 'error'; text: string } | null>(null);

  const load = useCallback(
    async (silent = false) => {
      if (!silent) setLoading(true);
      try {
        const result = await api.getAdminBackups({ limit: PAGE_SIZE, offset });
        setData(result);
        setError(null);
      } catch (err) {
        const message = getErrorMessage(err, 'No se pudieron cargar los respaldos');
        if (silent) setFeedback({ type: 'error', text: message });
        else setError(message);
      } finally {
        if (!silent) setLoading(false);
      }
    },
    [offset]
  );

  useEffect(() => {
    void Promise.resolve().then(() => load());
  }, [load]);

  const handleCreate = async () => {
    setCreating(true);
    setFeedback(null);
    try {
      const result = await api.createAdminBackup();
      setFeedback({
        type: 'ok',
        text: `${result.mensaje}: ${result.archivo} (${formatBytes(result.tamano_bytes)})`,
      });
      if (offset !== 0) setOffset(0);
      else await load(true);
    } catch (err) {
      setFeedback({
        type: 'error',
        text: getErrorMessage(err, 'No se pudo crear el backup. Verificá que pg_dump esté disponible.'),
      });
    } finally {
      setCreating(false);
    }
  };

  const handleDownload = async (backup: AdminBackupFileInfo) => {
    setDownloading(backup.nombre);
    setFeedback(null);
    try {
      const blob = await api.downloadAdminBackup(backup.nombre);
      triggerBlobDownload(blob, backup.nombre);
    } catch (err) {
      setFeedback({
        type: 'error',
        text: getErrorMessage(err, 'No se pudo descargar el backup'),
      });
    } finally {
      setDownloading(null);
    }
  };

  const handleConfirmDelete = async () => {
    if (!confirmTarget) return;
    const target = confirmTarget;
    setDeleting(target.nombre);
    try {
      const result = await api.deleteAdminBackup(target.nombre);
      setFeedback({ type: 'ok', text: `${result.mensaje}: ${target.nombre}` });
      setConfirmTarget(null);
      if (data?.backups.length === 1 && offset > 0) {
        setOffset(Math.max(0, offset - PAGE_SIZE));
      } else {
        await load(true);
      }
    } catch (err) {
      setConfirmTarget(null);
      setFeedback({ type: 'error', text: getErrorMessage(err, 'No se pudo eliminar el backup') });
    } finally {
      setDeleting(null);
    }
  };

  const rowBusy = creating || downloading !== null || deleting !== null;

  return (
    <div className="space-y-4">
      <div className="min-w-0 bg-slate-950/65 backdrop-blur-md border border-white/[0.08] rounded-xl">
        <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between px-5 py-4 border-b border-slate-800">
          <div className="min-w-0">
            <p className="text-[11px] uppercase tracking-[0.16em] text-slate-400">Backups</p>
            <p className="text-xs text-slate-400 mt-1">
              Archivos de respaldo reales generados con pg_dump en el servidor.
            </p>
          </div>
          <Button
            onClick={() => void handleCreate()}
            isLoading={creating}
            disabled={creating || downloading !== null || deleting !== null}
            className="flex-shrink-0"
          >
            <DatabaseBackup className="w-4 h-4" strokeWidth={1.5} aria-hidden="true" />
            Crear backup manual
          </Button>
        </div>
        <div className="px-5 py-4 space-y-4">
          {feedback && (
            <AdminFeedbackBanner type={feedback.type}>{feedback.text}</AdminFeedbackBanner>
          )}

          {loading && !data ? (
            <div className="space-y-3">
              {[0, 1, 2, 3].map((i) => (
                <Skeleton key={i} className="h-12 w-full" />
              ))}
            </div>
          ) : error && !data ? (
            <div className="py-10 text-center space-y-3">
              <p className="text-sm text-red-400">{error}</p>
              <button
                type="button"
                onClick={() => void load()}
                className="inline-flex items-center gap-2 text-sm text-emerald-400 hover:text-emerald-300 transition-colors"
              >
                <RefreshCw className="w-4 h-4" strokeWidth={1.5} aria-hidden="true" /> Reintentar
              </button>
            </div>
          ) : data && data.backups.length > 0 ? (
            <>
              {error && <p className="text-xs text-red-400">{error}</p>}
              <AdminBackupsTable
                backups={data.backups}
                downloading={downloading}
                disabled={rowBusy || loading}
                onDownload={(backup) => void handleDownload(backup)}
                onDelete={(backup) => {
                  setFeedback(null);
                  setConfirmTarget(backup);
                }}
              />
              <AdminPagination
                total={data.total}
                limit={PAGE_SIZE}
                offset={offset}
                onOffsetChange={setOffset}
                disabled={rowBusy || loading}
              />
            </>
          ) : (
            <div className="py-12 text-center">
              <DatabaseBackup
                className="mx-auto w-6 h-6 text-slate-400"
                strokeWidth={1.5}
                aria-hidden="true"
              />
              <p className="text-sm font-medium text-white mt-3">Sin respaldos</p>
              <p className="text-xs text-slate-400 mt-1">
                Todavía no hay backups creados. Usá el botón superior para generar uno.
              </p>
            </div>
          )}
        </div>
      </div>

      <AdminConfirmModal
        open={confirmTarget !== null}
        title="Eliminar backup"
        description={
          <>
            ¿Confirmás que querés eliminar{' '}
            <span className="font-mono text-xs text-white break-all">
              {confirmTarget?.nombre}
            </span>
            ? Esta acción borra el archivo del disco y no se puede deshacer.
          </>
        }
        confirmLabel="Eliminar backup"
        loading={deleting !== null}
        onConfirm={() => void handleConfirmDelete()}
        onCancel={() => setConfirmTarget(null)}
      />
    </div>
  );
}
