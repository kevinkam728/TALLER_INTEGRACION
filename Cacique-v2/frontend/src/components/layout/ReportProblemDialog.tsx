'use client';

import { useEffect, useState } from 'react';
import { api } from '@/lib/api';
import { Button } from '@/components/ui/button';
import { Input, Textarea } from '@/components/ui/input';
import { Select } from '@/components/ui/select';
import { CheckCircle2, Flag, X } from 'lucide-react';

const TYPE_OPTIONS = [
  { value: 'fallo', label: 'Fallo técnico' },
  { value: 'dato_incorrecto', label: 'Dato incorrecto' },
  { value: 'contenido', label: 'Contenido inapropiado' },
  { value: 'otro', label: 'Otro' },
];

interface Props {
  onClose: () => void;
}

export function ReportProblemDialog({ onClose }: Props) {
  const [tipo, setTipo] = useState('fallo');
  const [referencia, setReferencia] = useState('');
  const [descripcion, setDescripcion] = useState('');
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [sent, setSent] = useState(false);

  useEffect(() => {
    const handleKey = (event: KeyboardEvent) => {
      if (event.key === 'Escape' && !submitting) onClose();
    };
    window.addEventListener('keydown', handleKey);
    return () => window.removeEventListener('keydown', handleKey);
  }, [submitting, onClose]);

  const handleSubmit = async () => {
    const trimmed = descripcion.trim();
    if (!trimmed) {
      setError('Describí el problema antes de enviar el reporte.');
      return;
    }
    setSubmitting(true);
    setError(null);
    try {
      await api.createReport({
        tipo,
        referencia: referencia.trim() || null,
        descripcion: trimmed,
      });
      setSent(true);
    } catch (err) {
      setError(err instanceof Error && err.message ? err.message : 'No se pudo enviar el reporte');
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div
      className="fixed inset-0 z-[70] flex items-center justify-center p-4"
      role="dialog"
      aria-modal="true"
      aria-labelledby="report-problem-title"
    >
      <button
        type="button"
        aria-label="Cerrar diálogo de reporte"
        className="absolute inset-0 bg-black/70 backdrop-blur-sm cursor-default"
        onClick={() => {
          if (!submitting) onClose();
        }}
      />
      <div className="relative w-full max-w-md rounded-xl border border-slate-700 bg-slate-900 p-5 shadow-2xl">
        <div className="flex items-start justify-between gap-3">
          <div className="flex items-center gap-2.5 min-w-0">
            <span className="w-9 h-9 rounded-lg bg-amber-500/15 border border-amber-500/25 flex items-center justify-center flex-shrink-0">
              <Flag className="w-4 h-4 text-amber-400" />
            </span>
            <div className="min-w-0">
              <h2 id="report-problem-title" className="text-base font-semibold text-white">
                Reportar problema
              </h2>
              <p className="text-xs text-slate-400">
                El reporte llega a los administradores para moderación.
              </p>
            </div>
          </div>
          <button
            type="button"
            onClick={onClose}
            disabled={submitting}
            aria-label="Cerrar"
            className="p-1.5 rounded-lg text-slate-400 hover:text-white hover:bg-slate-800 disabled:opacity-50"
          >
            <X className="w-4 h-4" />
          </button>
        </div>

        {sent ? (
          <div className="mt-5 space-y-4 text-center">
            <CheckCircle2 className="w-10 h-10 text-emerald-400 mx-auto" />
            <div>
              <p className="text-sm font-medium text-white">Reporte enviado</p>
              <p className="text-xs text-slate-400 mt-1">
                Gracias por avisar. Un administrador lo va a revisar.
              </p>
            </div>
            <Button onClick={onClose} className="w-full">
              Cerrar
            </Button>
          </div>
        ) : (
          <form
            className="mt-4 space-y-3"
            onSubmit={(e) => {
              e.preventDefault();
              void handleSubmit();
            }}
          >
            <Select
              label="Tipo de problema"
              id="report-problem-type"
              value={tipo}
              onChange={(e) => setTipo(e.target.value)}
              options={TYPE_OPTIONS}
              disabled={submitting}
            />
            <Input
              label="Referencia (opcional)"
              id="report-problem-ref"
              value={referencia}
              onChange={(e) => setReferencia(e.target.value)}
              placeholder="Ej: partido #123, usuario, pantalla..."
              disabled={submitting}
            />
            <Textarea
              label="Descripción"
              id="report-problem-desc"
              value={descripcion}
              onChange={(e) => setDescripcion(e.target.value)}
              placeholder="Contanos qué pasó con el mayor detalle posible."
              rows={4}
              disabled={submitting}
            />
            {error && (
              <p role="alert" className="text-xs text-red-300 bg-red-500/10 border border-red-500/30 rounded-lg px-3 py-2 break-words">
                {error}
              </p>
            )}
            <div className="flex flex-col-reverse sm:flex-row sm:justify-end gap-2 pt-1">
              <Button type="button" variant="outline" onClick={onClose} disabled={submitting}>
                Cancelar
              </Button>
              <Button type="submit" isLoading={submitting}>
                Enviar reporte
              </Button>
            </div>
          </form>
        )}
      </div>
    </div>
  );
}
