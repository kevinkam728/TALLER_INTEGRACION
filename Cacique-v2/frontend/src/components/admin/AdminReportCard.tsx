'use client';

import { useEffect, useState } from 'react';
import type { AdminReporte, AdminReporteUpdate } from '@/lib/types';
import { Button } from '@/components/ui/button';
import { Select } from '@/components/ui/select';
import { Textarea } from '@/components/ui/input';
import { cn, formatDateTime } from '@/lib/utils';
import { getErrorMessage } from '@/components/admin/admin-utils';
import { Save } from 'lucide-react';

const STATUS_OPTIONS = [
  { value: 'pendiente', label: 'Pendiente' },
  { value: 'en_revision', label: 'En revisión' },
  { value: 'resuelto', label: 'Resuelto' },
  { value: 'rechazado', label: 'Rechazado' },
];

const STATUS_LABELS: Record<string, string> = {
  pendiente: 'Pendiente',
  en_revision: 'En revisión',
  resuelto: 'Resuelto',
  rechazado: 'Rechazado',
};

const STATUS_TONES: Record<string, { dot: string; text: string }> = {
  pendiente: { dot: 'bg-amber-500', text: 'text-amber-400' },
  en_revision: { dot: 'bg-emerald-500', text: 'text-emerald-400' },
  resuelto: { dot: 'bg-emerald-400', text: 'text-emerald-400' },
  rechazado: { dot: 'bg-red-500', text: 'text-red-400' },
};

const TYPE_LABELS: Record<string, string> = {
  fallo: 'Fallo',
  error: 'Error técnico',
  mejora: 'Mejora',
  sugerencia: 'Sugerencia',
  contenido: 'Contenido',
  otro: 'Otro',
};

interface Props {
  reporte: AdminReporte;
  onSave: (id: number, data: AdminReporteUpdate) => Promise<void>;
}

export function AdminReportCard({ reporte, onSave }: Props) {
  const [estado, setEstado] = useState(reporte.estado);
  const [nota, setNota] = useState(reporte.nota_admin ?? '');
  const [saving, setSaving] = useState(false);
  const [feedback, setFeedback] = useState<{ type: 'ok' | 'error'; text: string } | null>(null);

  useEffect(() => {
    void Promise.resolve().then(() => {
      setEstado(reporte.estado);
      setNota(reporte.nota_admin ?? '');
    });
  }, [reporte.estado, reporte.nota_admin]);

  const handleSave = async () => {
    setSaving(true);
    setFeedback(null);
    try {
      const trimmed = nota.trim();
      await onSave(reporte.id_reporte, {
        estado,
        nota_admin: trimmed ? trimmed : null,
      });
      setFeedback({ type: 'ok', text: 'Cambios guardados correctamente' });
    } catch (err) {
      setFeedback({ type: 'error', text: getErrorMessage(err, 'No se pudo guardar el reporte') });
    } finally {
      setSaving(false);
    }
  };

  const tone = STATUS_TONES[reporte.estado] ?? {
    dot: 'bg-slate-500',
    text: 'text-slate-400',
  };

  return (
    <div className="min-w-0 bg-slate-950/65 backdrop-blur-md border border-white/[0.08] rounded-xl">
      <div className="px-5 py-4 space-y-3">
        <div className="flex flex-wrap items-center gap-x-3 gap-y-1.5">
          <span
            className={cn(
              'inline-flex items-center gap-1.5 text-[11px] font-medium uppercase tracking-[0.1em]',
              tone.text
            )}
          >
            <span className={cn('h-1.5 w-1.5 rounded-full', tone.dot)} aria-hidden="true" />
            {STATUS_LABELS[reporte.estado] ?? reporte.estado}
          </span>
          <span className="text-[11px] uppercase tracking-[0.1em] text-slate-400">
            {TYPE_LABELS[reporte.tipo] ?? reporte.tipo}
          </span>
          <span className="text-xs text-slate-400 tabular-nums">#{reporte.id_reporte}</span>
          <span className="text-xs text-slate-400 truncate">
            {reporte.id_usuario !== null ? `Usuario #${reporte.id_usuario}` : 'Usuario eliminado'}
          </span>
          <span className="text-xs text-slate-400 ml-auto whitespace-nowrap">
            {formatDateTime(reporte.creado_at)}
          </span>
        </div>

        {reporte.referencia && (
          <p className="text-xs text-slate-400 break-words">
            Referencia: <span className="text-slate-300 font-mono">{reporte.referencia}</span>
          </p>
        )}

        <p className="text-sm text-white whitespace-pre-wrap break-words">
          {reporte.descripcion}
        </p>

        {reporte.resuelto_at && (
          <p className="text-xs text-slate-400">
            Resuelto el {formatDateTime(reporte.resuelto_at)}
            {reporte.resuelto_por !== null ? ` por admin #${reporte.resuelto_por}` : ''}
          </p>
        )}

        <div className="grid gap-3 pt-3 border-t border-slate-800 sm:grid-cols-[200px_minmax(0,1fr)_auto] sm:items-end">
          <Select
            label={`Estado del reporte #${reporte.id_reporte}`}
            id={`report-status-${reporte.id_reporte}`}
            value={estado}
            onChange={(e) => setEstado(e.target.value)}
            options={
              STATUS_LABELS[reporte.estado] && !STATUS_OPTIONS.some((o) => o.value === reporte.estado)
                ? [...STATUS_OPTIONS, { value: reporte.estado, label: reporte.estado }]
                : STATUS_OPTIONS
            }
            disabled={saving}
          />
          <Textarea
            label={`Nota admin del reporte #${reporte.id_reporte}`}
            id={`report-note-${reporte.id_reporte}`}
            value={nota}
            onChange={(e) => setNota(e.target.value)}
            placeholder="Nota interna de moderación (opcional)"
            rows={2}
            className="min-h-[70px]"
            disabled={saving}
          />
          <Button
            onClick={() => void handleSave()}
            isLoading={saving}
            disabled={saving}
            className="sm:mb-0.5"
          >
            <Save className="w-4 h-4" strokeWidth={1.5} aria-hidden="true" />
            Guardar cambios
          </Button>
        </div>

        {feedback && (
          <p
            role="status"
            className={cn(
              'text-xs rounded-md px-3 py-2 border break-words',
              feedback.type === 'ok'
                ? 'bg-emerald-400/10 border-emerald-500/25 text-emerald-400'
                : 'bg-red-500/10 border-red-500/25 text-red-400'
            )}
          >
            {feedback.text}
          </p>
        )}
      </div>
    </div>
  );
}
