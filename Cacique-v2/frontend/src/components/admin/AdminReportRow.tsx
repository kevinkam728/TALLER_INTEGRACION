'use client';

import { useState } from 'react';
import type { AdminReporte } from '@/lib/types';
import { Button } from '@/components/ui/button';
import { Textarea } from '@/components/ui/input';
import { api } from '@/lib/api';
import { getErrorMessage } from '@/components/admin/admin-utils';
import { cn, formatDateTime } from '@/lib/utils';
import { ArrowRight, ChevronUp, Edit2, Flag } from 'lucide-react';

type Estado = 'pendiente' | 'en_revision' | 'resuelto' | 'rechazado';

interface ActionBtn {
  label: string;
  estado: Estado;
  variant: 'outline' | 'ghost';
  className: string;
  icon: React.ElementType;
  title: string;
}

const ACTIONS: Record<Estado, ActionBtn[]> = {
  pendiente: [
    {
      label: 'Revisar',
      estado: 'en_revision',
      variant: 'outline',
      className: 'px-2 py-1 text-xs text-white border-slate-800 hover:bg-slate-800',
      icon: Flag,
      title: 'Marcar como en revisión',
    },
    {
      label: 'Resolver',
      estado: 'resuelto',
      variant: 'outline',
      className:
        'px-2 py-1 text-xs text-emerald-400 border-emerald-500/40 hover:bg-emerald-400/10',
      icon: Flag,
      title: 'Marcar como resuelto',
    },
    {
      label: 'Rechazar',
      estado: 'rechazado',
      variant: 'outline',
      className: 'px-2 py-1 text-xs text-red-400 border-red-500/40 hover:bg-red-500/10',
      icon: Flag,
      title: 'Rechazar reporte',
    },
  ],
  en_revision: [
    {
      label: 'Resolver',
      estado: 'resuelto',
      variant: 'outline',
      className:
        'px-2 py-1 text-xs text-emerald-400 border-emerald-500/40 hover:bg-emerald-400/10',
      icon: Flag,
      title: 'Marcar como resuelto',
    },
    {
      label: 'Rechazar',
      estado: 'rechazado',
      variant: 'outline',
      className: 'px-2 py-1 text-xs text-red-400 border-red-500/40 hover:bg-red-500/10',
      icon: Flag,
      title: 'Rechazar reporte',
    },
    {
      label: 'Reabrir',
      estado: 'pendiente',
      variant: 'outline',
      className: 'px-2 py-1 text-xs text-amber-400 border-amber-500/40 hover:bg-amber-500/10',
      icon: Flag,
      title: 'Reabrir reporte',
    },
  ],
  resuelto: [
    {
      label: 'Reabrir',
      estado: 'pendiente',
      variant: 'outline',
      className: 'px-2 py-1 text-xs text-amber-400 border-amber-500/40 hover:bg-amber-500/10',
      icon: Flag,
      title: 'Reabrir reporte',
    },
  ],
  rechazado: [
    {
      label: 'Reabrir',
      estado: 'pendiente',
      variant: 'outline',
      className: 'px-2 py-1 text-xs text-amber-400 border-amber-500/40 hover:bg-amber-500/10',
      icon: Flag,
      title: 'Reabrir reporte',
    },
  ],
};

const ESTADO_LABELS: Record<Estado, string> = {
  pendiente: 'Pendiente',
  en_revision: 'En revisión',
  resuelto: 'Resuelto',
  rechazado: 'Rechazado',
};

const ESTADO_TONES: Record<Estado, { dot: string; text: string }> = {
  pendiente: { dot: 'bg-amber-500', text: 'text-amber-400' },
  en_revision: { dot: 'bg-emerald-500', text: 'text-emerald-400' },
  resuelto: { dot: 'bg-emerald-400', text: 'text-emerald-400' },
  rechazado: { dot: 'bg-red-500', text: 'text-red-400' },
};

interface Props {
  reporte: AdminReporte;
  disabled: boolean;
  onSaved: () => void;
  onFeedback: (type: 'ok' | 'error', text: string) => void;
}

export function AdminReportRow({ reporte, disabled, onSaved, onFeedback }: Props) {
  const estado = reporte.estado as Estado;
  const [submitting, setSubmitting] = useState(false);
  const [editingNote, setEditingNote] = useState(false);
  const [noteValue, setNoteValue] = useState(reporte.nota_admin ?? '');
  const [expanded, setExpanded] = useState(false);
  const [rowError, setRowError] = useState<string | null>(null);

  const isSubmitting = submitting;
  const estadoTone = ESTADO_TONES[estado];

  const handleAction = async (nextEstado: Estado) => {
    if (isSubmitting) return;
    setSubmitting(true);
    setRowError(null);
    try {
      // Enviar la nota actual para preservarla (el backend sobrescribe nota_admin)
      await api.updateAdminReport(reporte.id_reporte, {
        estado: nextEstado,
        nota_admin: reporte.nota_admin,
      });
      onFeedback('ok', `Reporte #${reporte.id_reporte} ${ESTADO_LABELS[nextEstado]}`);
      void onSaved();
    } catch (err) {
      const message = getErrorMessage(err, 'No se pudo actualizar el estado');
      setRowError(message);
      onFeedback('error', message);
    } finally {
      setSubmitting(false);
    }
  };

  const handleSaveNote = async () => {
    if (isSubmitting) return;
    setSubmitting(true);
    setRowError(null);
    try {
      await api.updateAdminReport(reporte.id_reporte, {
        estado,
        nota_admin: noteValue.trim() || null,
      });
      setEditingNote(false);
      onFeedback('ok', 'Nota guardada correctamente');
      void onSaved();
    } catch (err) {
      const message = getErrorMessage(err, 'No se pudo guardar la nota');
      setRowError(message);
      onFeedback('error', message);
    } finally {
      setSubmitting(false);
    }
  };

  const handleCancelNote = () => {
    setNoteValue(reporte.nota_admin ?? '');
    setEditingNote(false);
    setRowError(null);
  };

  return (
    <>
      <tr className="border-t border-slate-800 align-middle group hover:bg-slate-800/40">
        <td className="px-4 py-3 max-w-[340px] min-w-[220px]">
          <div className="min-w-0">
            <div className="flex items-start gap-2">
              <span className="text-[11px] font-medium text-slate-400 tabular-nums whitespace-nowrap">
                #{reporte.id_reporte}
              </span>
              <span className="ml-auto text-xs text-slate-400 whitespace-nowrap">
                {formatDateTime(reporte.creado_at)}
              </span>
            </div>
            <p
              className={cn(
                'text-sm text-white break-words leading-snug mt-1.5 min-w-0',
                expanded ? 'line-clamp-none' : 'line-clamp-2'
              )}
              title={expanded ? undefined : reporte.descripcion}
            >
              {reporte.descripcion}
            </p>
            {reporte.referencia && (
              <p className="text-xs text-slate-400 break-words mt-1">
                Referencia: <span className="text-slate-300 font-mono">{reporte.referencia}</span>
              </p>
            )}
            <p className="text-xs text-slate-400 mt-2 whitespace-nowrap">
              {reporte.nombre_usuario
                ? `Reportado por ${reporte.nombre_usuario}`
                : `Usuario #${reporte.id_usuario ?? '—'}`}
            </p>
            {!expanded && reporte.descripcion.length > 120 && (
              <button
                type="button"
                onClick={(e) => {
                  e.stopPropagation();
                  setExpanded(true);
                }}
                className="text-xs text-emerald-400 mt-1.5 hover:text-emerald-300 flex items-center gap-1 transition-colors"
              >
                Ver más <ArrowRight className="w-3 h-3" strokeWidth={1.5} aria-hidden="true" />
              </button>
            )}
            {expanded && (
              <button
                type="button"
                onClick={() => setExpanded(false)}
                className="text-xs text-slate-400 mt-1.5 hover:text-white flex items-center gap-1 transition-colors"
              >
                Ver menos <ChevronUp className="w-3 h-3" strokeWidth={1.5} aria-hidden="true" />
              </button>
            )}
          </div>
        </td>

        <td className="px-4 py-3 whitespace-nowrap">
          <span className="text-[11px] uppercase tracking-[0.1em] text-slate-400">
            {reporte.tipo}
          </span>
        </td>

        <td className="px-4 py-3 whitespace-nowrap">
          <span
            className={cn(
              'inline-flex items-center gap-1.5 text-[11px] font-medium uppercase tracking-[0.1em]',
              estadoTone.text
            )}
          >
            <span
              className={cn('h-1.5 w-1.5 rounded-full', estadoTone.dot)}
              aria-hidden="true"
            />
            {ESTADO_LABELS[estado]}
          </span>
        </td>

        <td className="px-4 py-3">
          <div className="flex flex-wrap items-center justify-end gap-1.5">
            {ACTIONS[estado].map((action) => (
              <Button
                key={action.estado}
                type="button"
                size="sm"
                variant={action.variant}
                className={cn(action.className, disabled && 'opacity-50 pointer-events-none')}
                disabled={disabled || isSubmitting}
                onClick={() => void handleAction(action.estado)}
                title={action.title}
              >
                {action.label}
              </Button>
            ))}
            <div className="flex items-center gap-1">
              <Button
                type="button"
                size="sm"
                variant="outline"
                className="px-2 py-1 text-xs text-slate-400 border-slate-800 hover:bg-slate-800 hover:text-white"
                disabled={disabled || isSubmitting}
                onClick={() => setEditingNote(!editingNote)}
                title={editingNote ? 'Cerrar nota' : reporte.nota_admin ? 'Editar nota' : 'Agregar nota'}
                aria-label={editingNote ? 'Cerrar nota' : reporte.nota_admin ? 'Editar nota' : 'Agregar nota'}
              >
                {reporte.nota_admin ? (
                  <Flag className="w-3.5 h-3.5 text-emerald-400" strokeWidth={1.5} aria-hidden="true" />
                ) : (
                  <Edit2 className="w-3.5 h-3.5 text-slate-400" strokeWidth={1.5} aria-hidden="true" />
                )}
                <span className="hidden sm:inline ml-1 text-[10px]">Nota</span>
              </Button>
            </div>
          </div>
          {rowError && (
            <p className="text-xs text-red-400 bg-red-500/10 border border-red-500/25 rounded-md px-2.5 py-1.5 mt-1.5 break-words">
              {rowError}
            </p>
          )}
        </td>
      </tr>

      {/* Subfila de nota (colapsable) */}
      {editingNote && (
        <tr className="border-t border-slate-800/70">
          <td colSpan={4} className="px-4 py-3">
            <div className="flex flex-col sm:flex-row sm:items-start sm:justify-between gap-3">
              <div className="min-w-0">
                <Textarea
                  value={noteValue}
                  onChange={(e) => setNoteValue(e.target.value)}
                  placeholder="Nota interna de moderación..."
                  rows={2}
                  className="min-w-0"
                  disabled={isSubmitting}
                />
              </div>
              <div className="flex items-end gap-2">
                <Button
                  type="button"
                  size="sm"
                  variant="outline"
                  onClick={handleCancelNote}
                  disabled={isSubmitting}
                  className="px-2.5 py-1.5 text-xs"
                >
                  Cancelar
                </Button>
                <Button
                  type="button"
                  size="sm"
                  onClick={handleSaveNote}
                  isLoading={isSubmitting}
                  disabled={isSubmitting}
                  className="px-2.5 py-1.5 text-xs"
                >
                  Guardar nota
                </Button>
              </div>
            </div>
          </td>
        </tr>
      )}
    </>
  );
}
