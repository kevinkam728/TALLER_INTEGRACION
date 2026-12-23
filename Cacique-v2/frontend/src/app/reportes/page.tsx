'use client';

import { useCallback, useEffect, useRef, useState } from 'react';
import { useRouter } from 'next/navigation';
import { useAuth } from '@/lib/auth-context';
import { api } from '@/lib/api';
import type { AdminReporteCreate, ReporteMe } from '@/lib/types';
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card';
import { Badge } from '@/components/ui/badge';
import { Button } from '@/components/ui/button';
import { Input, Textarea } from '@/components/ui/input';
import { Skeleton } from '@/components/ui/skeleton';
import { ChevronDown, Flag, RefreshCw } from 'lucide-react';
import { formatDateTime } from '@/lib/utils';

const MAX_DESCRIPCION = 4000;

const CARD_SURFACE = 'bg-slate-950/65 backdrop-blur-md border border-white/[0.08]';

const TIPO_OPTIONS: { value: string; label: string }[] = [
  { value: 'fallo', label: 'Reportar un problema' },
  { value: 'error', label: 'Error técnico' },
  { value: 'mejora', label: 'Sugerencia de mejora' },
  { value: 'sugerencia', label: 'Sugerencia general' },
  { value: 'contenido', label: 'Contenido inapropiado' },
  { value: 'otro', label: 'Otro' },
];

const TIPO_LABELS: Record<string, string> = {
  fallo: 'Problema',
  problema: 'Problema',
  error: 'Error técnico',
  mejora: 'Mejora',
  sugerencia: 'Sugerencia',
  contenido: 'Contenido',
  otro: 'Otro',
};

function formatTipoLabel(tipo: string): string {
  return (
    TIPO_LABELS[tipo] ??
    `${tipo.charAt(0).toUpperCase()}${tipo.slice(1).replace(/_/g, ' ')}`
  );
}

const ESTADO_LABELS: Record<string, string> = {
  pendiente: 'Pendiente',
  en_revision: 'En revisión',
  resuelto: 'Resuelto',
  rechazado: 'Rechazado',
};

const ESTADO_VARIANTS: Record<string, 'default' | 'outline' | 'success' | 'warning' | 'danger' | 'info'> = {
  pendiente: 'warning',
  en_revision: 'info',
  resuelto: 'success',
  rechazado: 'danger',
};

export default function ReportesPage() {
  // -------- Hooks (siempre al inicio, antes de cualquier early return) --------
  const { isAuthenticated, isLoading: authLoading } = useAuth();
  const router = useRouter();

  // -------- Estado del formulario --------
  const [tipo, setTipo] = useState<string>('fallo');
  const [referencia, setReferencia] = useState('');
  const [descripcion, setDescripcion] = useState('');
  const [submitting, setSubmitting] = useState(false);
  const [submitError, setSubmitError] = useState<string | null>(null);
  const [sent, setSent] = useState(false);
  const submitRef = useRef(false);

  // -------- Mis reportes --------
  const [myReports, setMyReports] = useState<ReporteMe[] | null>(null);
  const [myReportsLoading, setMyReportsLoading] = useState(true);
  const [myReportsError, setMyReportsError] = useState<string | null>(null);
  const loadSeq = useRef(0);

  const loadMyReports = useCallback(async (silent = false) => {
    const seq = ++loadSeq.current;
    if (!silent) setMyReportsLoading(true);
    try {
      const data = await api.getMyReports({ limit: 50, offset: 0 });
      if (seq !== loadSeq.current) return;
      setMyReports(data);
      setMyReportsError(null);
    } catch (err) {
      if (seq !== loadSeq.current) return;
      if (!silent) {
        setMyReportsError(
          err instanceof Error ? err.message : 'No se pudieron cargar tus reportes'
        );
      }
    } finally {
      if (seq === loadSeq.current) setMyReportsLoading(false);
    }
  }, []);

  useEffect(() => {
    void Promise.resolve().then(() => loadMyReports());
  }, [loadMyReports]);

  // -------- Protección de ruta (después de los hooks) --------
  if (authLoading) {
    return null;
  }
  if (!isAuthenticated) {
    return (
      <div className="flex items-center justify-center min-h-[400px] p-4">
        <Card className="w-full max-w-md p-6">
          <CardHeader className="text-center">
            <CardTitle>Iniciá sesión para enviar reportes</CardTitle>
            <p className="text-slate-400 text-sm mt-1">
              Creá una cuenta o iniciá sesión para reportar problemas o enviar sugerencias.
            </p>
          </CardHeader>
          <CardContent className="pt-6">
            <Button
              className="w-full"
              onClick={() => router.push('/login?next=/reportes')}
            >
              Iniciar sesión
            </Button>
          </CardContent>
        </Card>
      </div>
    );
  }

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (submitRef.current) return; // bloqueo contra doble envío
    const trimmed = descripcion.trim();
    if (!trimmed) {
      setSubmitError('Describí el problema o sugerencia antes de enviar.');
      return;
    }
    submitRef.current = true;
    setSubmitting(true);
    setSubmitError(null);
    try {
      await api.createReport({
        tipo,
        referencia: referencia.trim() || null,
        descripcion: trimmed,
      } as AdminReporteCreate);
      setSent(true);
      setDescripcion('');
      setReferencia('');
      // Refrescar lista de mis reportes automáticamente
      void loadMyReports(true);
    } catch (err) {
      const message = err instanceof Error ? err.message : String(err);
      if (message.includes('401')) {
        setSubmitError('Sesión expirada. Iniciá sesión de nuevo.');
        router.push('/login?next=/reportes');
      } else {
        setSubmitError(message || 'No se pudo enviar el reporte');
      }
    } finally {
      setSubmitting(false);
      submitRef.current = false;
    }
  };

  const handleReset = () => {
    setTipo('fallo');
    setReferencia('');
    setDescripcion('');
    setSubmitError(null);
  };

  const hasFormContent = referencia.length > 0 || descripcion.length > 0;
  const canSubmit = descripcion.trim().length > 0;
  const handleRetry = () => void loadMyReports();

  return (
    <div className="w-full max-w-6xl mx-auto space-y-6 p-4 lg:p-6">
      <div>
        <h1 className="text-2xl font-bold text-white">Reportes y sugerencias</h1>
        <p className="text-slate-400 mt-1">
          Envianos un reporte de problema o una sugerencia de mejora. Revisamos cada envío y podés seguir el estado acá mismo.
        </p>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-12 gap-6 items-start">
        {/* -------- Formulario -------- */}
        <Card className={`${CARD_SURFACE} lg:col-span-7`}>
          <CardHeader>
            <CardTitle className="flex items-center gap-2">
              <Flag className="w-5 h-5 text-emerald-400" />
              {sent ? 'Reporte enviado' : 'Nuevo reporte'}
            </CardTitle>
          </CardHeader>
          <CardContent className="space-y-4">
            {sent ? (
              <div className="space-y-4 text-center">
                <div className="w-10 h-10 rounded-full bg-emerald-500/20 flex items-center justify-center mx-auto">
                  <Flag className="w-5 h-5 text-emerald-400" />
                </div>
                <p className="text-sm font-medium text-white">Gracias por tu reporte</p>
                <p className="text-xs text-slate-400 mt-1">
                  Lo revisaremos y te avisaremos por aquí cuando cambie su estado.
                </p>
                <Button
                  onClick={() => {
                    setSent(false);
                    setTipo('fallo');
                  }}
                  className="w-full sm:w-auto"
                >
                  Enviar otro
                </Button>
              </div>
            ) : (
              <form onSubmit={handleSubmit} className="space-y-4">
                <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
                  <div className="w-full">
                    <label
                      htmlFor="report-tipo"
                      className="block text-sm font-medium text-slate-300 mb-1.5"
                    >
                      Tipo
                    </label>
                    <div className="relative">
                      <select
                        id="report-tipo"
                        value={tipo}
                        onChange={(e) => setTipo(e.target.value)}
                        disabled={submitting}
                        className="w-full appearance-none rounded-lg border border-slate-700 bg-slate-900/50 pl-4 pr-9 py-2.5 text-white focus:outline-none focus-visible:ring-2 focus-visible:ring-emerald-500/50 focus-visible:border-emerald-500 disabled:opacity-50 disabled:cursor-not-allowed transition-all duration-200"
                      >
                        {TIPO_OPTIONS.map((option) => (
                          <option
                            key={option.value}
                            value={option.value}
                            className="bg-slate-900 text-slate-100"
                          >
                            {option.label}
                          </option>
                        ))}
                      </select>
                      <ChevronDown
                        aria-hidden="true"
                        className="pointer-events-none absolute right-3 top-1/2 -translate-y-1/2 w-4 h-4 text-slate-400"
                      />
                    </div>
                  </div>
                  <Input
                    label="Referencia (opcional)"
                    id="report-referencia"
                    value={referencia}
                    onChange={(e) => setReferencia(e.target.value)}
                    placeholder="Ej: partido #123, equipo, pantalla o URL"
                    disabled={submitting}
                    maxLength={200}
                    className="focus-visible:ring-emerald-500/50 focus-visible:border-emerald-500"
                  />
                </div>

                <div>
                  <div className="flex items-center justify-between gap-3 mb-1.5">
                    <label
                      htmlFor="report-descripcion"
                      className="text-sm font-medium text-slate-300"
                    >
                      Descripción
                    </label>
                    <div className="flex items-center gap-2 text-xs text-slate-400 tabular-nums">
                      {descripcion.length > MAX_DESCRIPCION * 0.9 && (
                        <span className="text-amber-400">Límite cercano</span>
                      )}
                      <span>
                        {descripcion.length} / {MAX_DESCRIPCION}
                      </span>
                    </div>
                  </div>
                  <Textarea
                    id="report-descripcion"
                    value={descripcion}
                    onChange={(e) => setDescripcion(e.target.value)}
                    placeholder="Contanos qué pasó con el mayor detalle posible."
                    rows={6}
                    disabled={submitting}
                    maxLength={MAX_DESCRIPCION}
                    className="min-h-[150px] resize-y focus-visible:ring-emerald-500/50 focus-visible:border-emerald-500"
                  />
                </div>

                {submitError && (
                  <p role="alert" className="text-xs text-red-300 bg-red-500/10 border border-red-500/30 rounded-lg px-3 py-2 break-words">
                    {submitError}
                  </p>
                )}
                <div className="flex flex-col-reverse sm:flex-row sm:justify-end gap-2 pt-1">
                  <Button
                    type="button"
                    variant="outline"
                    onClick={handleReset}
                    disabled={submitting || !hasFormContent}
                  >
                    Limpiar
                  </Button>
                  <Button
                    type="submit"
                    isLoading={submitting}
                    disabled={submitting || !canSubmit}
                  >
                    Enviar reporte
                  </Button>
                </div>
              </form>
            )}
          </CardContent>
        </Card>

        {/* -------- Mis reportes -------- */}
        <section className="lg:col-span-5 min-w-0">
          <div className="flex items-center justify-between gap-2">
            <h2 className="text-xl font-bold text-white">Mis reportes</h2>
            <Button
              variant="outline"
              size="sm"
              onClick={handleRetry}
              disabled={myReportsLoading}
              title="Actualizar mis reportes"
              aria-label="Actualizar mis reportes"
            >
              <RefreshCw className={`w-4 h-4 ${myReportsLoading ? 'animate-spin' : ''}`} />
            </Button>
          </div>

          {myReportsLoading && myReports === null ? (
            <div className="space-y-3 mt-3">
              {[0, 1, 2].map((i) => (
                <Skeleton key={i} className="h-12 w-full" />
              ))}
            </div>
          ) : myReportsError && myReports === null ? (
            <Card className={`${CARD_SURFACE} mt-3`}>
              <CardContent className="py-8 text-center space-y-3">
                <p className="text-sm text-red-400">{myReportsError}</p>
                <button type="button" onClick={handleRetry} className="inline-flex items-center gap-2 text-sm text-emerald-400 hover:text-emerald-300">
                  <RefreshCw className="w-4 h-4" /> Reintentar
                </button>
              </CardContent>
            </Card>
          ) : (
            <div className="mt-3 space-y-3">
              {myReports!.length === 0 ? (
                <Card className={CARD_SURFACE}>
                  <CardContent className="py-12 text-center space-y-3">
                    <div className="mx-auto w-10 h-10 rounded-full bg-slate-800 flex items-center justify-center">
                      <Flag className="w-5 h-5 text-slate-500" />
                    </div>
                    <p className="text-sm font-medium text-white">No tenés reportes aún</p>
                    <p className="text-xs text-slate-400 mt-1">
                      Enviá tu primer reporte o sugerencia de mejora desde el formulario.
                    </p>
                  </CardContent>
                </Card>
              ) : (
                <div className="space-y-3">
                  {myReports!.map((reporte) => (
                    <Card key={reporte.id_reporte} className={`${CARD_SURFACE} min-w-0`}>
                      <CardContent className="pt-4 space-y-3">
                        <div className="flex flex-wrap items-center gap-2">
                          <Badge
                            variant={ESTADO_VARIANTS[reporte.estado] ?? 'outline'}
                            size="sm"
                          >
                            {ESTADO_LABELS[reporte.estado] ?? reporte.estado}
                          </Badge>
                          <Badge variant="default" size="sm">
                            {formatTipoLabel(reporte.tipo)}
                          </Badge>
                          <span className="text-xs text-slate-400 tabular-nums">#{reporte.id_reporte}</span>
                          <span className="text-xs text-slate-400 tabular-nums ml-auto whitespace-nowrap">
                            {formatDateTime(reporte.creado_at)}
                          </span>
                        </div>

                        {reporte.referencia && (
                          <p className="text-xs text-slate-400 break-words">
                            Referencia: <span className="text-slate-300 font-mono">{reporte.referencia}</span>
                          </p>
                        )}

                        <p className="text-sm text-slate-200 whitespace-pre-wrap break-words">
                          {reporte.descripcion}
                        </p>

                        {reporte.resuelto_at && (
                          <p className="text-xs text-slate-400 tabular-nums">
                            Actualizado el {formatDateTime(reporte.resuelto_at)}
                          </p>
                        )}
                      </CardContent>
                    </Card>
                  ))}
                </div>
              )}
            </div>
          )}
        </section>
      </div>
    </div>
  );
}
