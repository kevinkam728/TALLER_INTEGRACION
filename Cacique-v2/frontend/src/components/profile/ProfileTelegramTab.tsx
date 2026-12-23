'use client';

import { useCallback, useEffect, useRef, useState } from 'react';
import {
  AlertTriangle,
  Copy,
  ExternalLink,
  Link2,
  Send,
} from 'lucide-react';
import { api } from '@/lib/api';
import type {
  TelegramLinkResponse,
  TelegramStatusDTO,
  TelegramTestResponse,
  TelegramUnlinkResponse,
  TelegramVerifyResponse,
} from '@/lib/types';
import { Button } from '@/components/ui/button';
import { Card, CardContent, CardTitle } from '@/components/ui/card';
import { Input } from '@/components/ui/input';
import { cn } from '@/lib/utils';

const POLL_INTERVAL_MS = 5000;
const TOKEN_TTL_MINUTES = 15;

const CARD_SURFACE = 'bg-slate-950/65 backdrop-blur-md border border-white/[0.08] rounded-xl';

type EstadoTelegram = 'no_vinculado' | 'pendiente' | 'vinculado';

function getErrorMessage(error: unknown, fallback: string): string {
  if (error instanceof Error && error.message) return error.message;
  if (
    typeof error === 'object' &&
    error !== null &&
    'message' in error &&
    typeof (error as { message?: unknown }).message === 'string'
  ) {
    const message = (error as { message: string }).message;
    if (message) return message;
  }
  return fallback;
}

function esEnlaceVencido(linkExpiresAt: string | null): boolean {
  return linkExpiresAt ? Date.now() > new Date(linkExpiresAt).getTime() : false;
}

export function ProfileTelegramTab() {
  const [status, setStatus] = useState<TelegramStatusDTO | null>(null);
  const [estado, setEstado] = useState<EstadoTelegram>('no_vinculado');
  const [deepLink, setDeepLink] = useState<string | null>(null);
  const [linkExpiresAt, setLinkExpiresAt] = useState<string | null>(null);
  const [testFeedback, setTestFeedback] = useState<{
    type: 'ok' | 'error';
    msg: string;
  } | null>(null);
  const [actionLoading, setActionLoading] = useState<string | null>(null);
  const [verificandoManual, setVerificandoManual] = useState(false);
  const pollRef = useRef<ReturnType<typeof setInterval> | null>(null);

  const fetchStatus = useCallback(async () => {
    try {
      const data = await api.getTelegramStatus();
      setStatus(data);
      if (!data.vinculado) {
        setEstado('no_vinculado');
      } else {
        setEstado('vinculado');
        setDeepLink(null);
      }
    } catch {
      setStatus(null);
    }
  }, []);

  useEffect(() => {
    void Promise.resolve().then(() => fetchStatus());
  }, [fetchStatus]);

  useEffect(() => {
    return () => {
      if (pollRef.current) {
        clearInterval(pollRef.current);
        pollRef.current = null;
      }
    };
  }, []);

  const startPolling = useCallback(() => {
    if (pollRef.current) {
      clearInterval(pollRef.current);
    }
    pollRef.current = setInterval(async () => {
      if (document.visibilityState !== 'visible') {
        return;
      }
      try {
        const data: TelegramVerifyResponse = await api.verifyTelegramLink();
        if (data.vinculado) {
          setEstado('vinculado');
          setDeepLink(null);
          setLinkExpiresAt(null);
          if (pollRef.current) {
            clearInterval(pollRef.current);
            pollRef.current = null;
          }
          await fetchStatus();
        }
      } catch {
        // El polling silencioso no debe fallar la pestaña ni trabar el botón manual.
      }
    }, POLL_INTERVAL_MS);
  }, [fetchStatus]);

  const tokenDeEnlace = useCallback(() => {
    if (!deepLink) return null;
    const start = deepLink.split('?start=');
    return start.length === 2 ? start[1] : null;
  }, [deepLink]);

  const handleGenerarEnlace = async () => {
    setActionLoading('generando');
    setTestFeedback(null);
    setVerificandoManual(false);
    try {
      const data: TelegramLinkResponse = await api.createTelegramLink();
      setDeepLink(data.deep_link);
      setLinkExpiresAt(data.expires_at);
      setEstado('pendiente');
      startPolling();
    } catch (error: unknown) {
      setTestFeedback({
        type: 'error',
        msg: getErrorMessage(error, 'No se pudo generar el enlace de vinculación'),
      });
    } finally {
      setActionLoading(null);
    }
  };

  const handleAbrirEnTelegram = () => {
    if (deepLink) {
      window.open(deepLink, '_blank');
    }
  };

  const handleCopiar = async (texto: string, exito: string, error: string) => {
    try {
      await navigator.clipboard.writeText(texto);
      setTestFeedback({ type: 'ok', msg: exito });
      setTimeout(() => setTestFeedback(null), 2000);
    } catch {
      setTestFeedback({ type: 'error', msg: error });
    }
  };

  const handleCopiarEnlace = () => {
    if (!deepLink) return;
    handleCopiar(deepLink, 'Enlace copiado al portapapeles', 'No se pudo copiar el enlace');
  };

  const handleCopiarComando = () => {
    const token = tokenDeEnlace();
    if (!token) return;
    handleCopiar(`/start ${token}`, 'Comando copiado al portapapeles', 'No se pudo copiar el comando');
  };

  const handleVerificar = async () => {
    setVerificandoManual(true);
    setTestFeedback(null);
    try {
      const data: TelegramVerifyResponse = await api.verifyTelegramLink();
      if (data.vinculado) {
        setEstado('vinculado');
        setDeepLink(null);
        setLinkExpiresAt(null);
        if (pollRef.current) {
          clearInterval(pollRef.current);
          pollRef.current = null;
        }
        await fetchStatus();
      } else {
        setTestFeedback({ type: 'error', msg: data.mensaje });
      }
    } catch (error: unknown) {
      setTestFeedback({
        type: 'error',
        msg: getErrorMessage(error, 'No se pudo verificar la vinculación'),
      });
    } finally {
      setVerificandoManual(false);
    }
  };

  const handleEnviarPrueba = async () => {
    setActionLoading('prueba');
    setTestFeedback(null);
    try {
      const data: TelegramTestResponse = await api.sendTelegramTest();
      setTestFeedback({ type: 'ok', msg: data.mensaje });
      setTimeout(() => setTestFeedback(null), 3000);
    } catch (error: unknown) {
      setTestFeedback({
        type: 'error',
        msg: getErrorMessage(error, 'No se pudo enviar la notificación de prueba'),
      });
    } finally {
      setActionLoading(null);
    }
  };

  const handleDesvincular = async () => {
    setActionLoading('desvinculando');
    setTestFeedback(null);
    try {
      const data: TelegramUnlinkResponse = await api.unlinkTelegram();
      setEstado('no_vinculado');
      setDeepLink(null);
      setLinkExpiresAt(null);
      if (pollRef.current) {
        clearInterval(pollRef.current);
        pollRef.current = null;
      }
      await fetchStatus();
      setTestFeedback({ type: 'ok', msg: data.mensaje });
      setTimeout(() => setTestFeedback(null), 3000);
    } catch (error: unknown) {
      setTestFeedback({
        type: 'error',
        msg: getErrorMessage(error, 'No se pudo desvincular la cuenta'),
      });
    } finally {
      setActionLoading(null);
    }
  };

  const botNoConfigurado = status ? !status.bot_configurado : true;
  const vinculado = estado === 'vinculado';
  const linkVencido = esEnlaceVencido(linkExpiresAt);

  const enmascararChatId = (chatId: string | null) => {
    if (!chatId) return null;
    if (chatId.length <= 4) return chatId;
    return '*' + chatId.slice(-4);
  };

  return (
    <section className="space-y-6">
      {/* Card principal: Notificaciones por Telegram */}
      <Card className={CARD_SURFACE}>
        <CardContent className="p-5 sm:p-6">
          <div className="flex items-start gap-3">
            <Send className="w-6 h-6 text-emerald-400 flex-shrink-0 mt-0.5" aria-hidden="true" />
            <div className="flex-1">
              <CardTitle className="text-white">
                Notificaciones por Telegram
              </CardTitle>
              <p className="text-sm text-slate-400 mt-1">
                Recibí alertas en tiempo real: inicio de partido, goles y
                resultado final.
              </p>
            </div>
          </div>

          {/* Bot no configurado */}
          {botNoConfigurado && (
            <div className="mt-5 rounded-lg bg-amber-500/10 border border-amber-500/30 p-4">
              <div className="flex items-start gap-3">
                <AlertTriangle className="w-5 h-5 text-amber-400 mt-0.5 shrink-0" aria-hidden="true" />
                <div className="flex-1">
                  <p className="text-sm text-amber-200">
                    El bot de Telegram no está configurado en el servidor.
                  </p>
                  <p className="text-sm text-amber-200 mt-1">
                    Falta definir <code className="text-amber-100">TELEGRAM_BOT_TOKEN</code> y{' '}
                    <code className="text-amber-100">TELEGRAM_BOT_USERNAME</code> en el backend.
                  </p>
                </div>
              </div>
            </div>
          )}

          <div className="mt-6 space-y-4">
            {/* Estado A: No vinculado */}
            {!botNoConfigurado && estado === 'no_vinculado' && (
              <div className="rounded-xl bg-slate-800/60 border border-slate-700 p-6 text-center">
                <Link2 className="w-8 h-8 text-slate-400 mx-auto mb-3" aria-hidden="true" />
                <h3 className="text-white font-semibold">Cuenta no vinculada</h3>
                <p className="text-slate-400 text-sm mt-1 max-w-xs mx-auto">
                  Generá un enlace único para vincular tu cuenta de Telegram y recibir
                  notificaciones de inicio de partido, goles y resultados finales de
                  tus equipos favoritos.
                </p>
                <Button
                  onClick={handleGenerarEnlace}
                  disabled={actionLoading === 'generando'}
                  className="mt-4 w-full md:w-auto"
                >
                  {actionLoading === 'generando' ? 'Generando...' : 'Generar enlace de vinculación'}
                </Button>
              </div>
            )}

            {/* Estado B: Enlace generado (pendiente) */}
            {!botNoConfigurado && estado === 'pendiente' && (
              <div className="space-y-4">
                <div className="rounded-xl bg-slate-800/60 border border-slate-700 p-4">
                  <div className="flex items-center gap-3 mb-3">
                    <Link2 className="w-5 h-5 text-emerald-400 shrink-0" aria-hidden="true" />
                    <span className="text-sm font-semibold text-white">Enlace de vinculación</span>
                  </div>
                  <div className="flex gap-2">
                    <Input
                      value={deepLink ?? ''}
                      readOnly
                      className="flex-1 text-sm"
                    />
                    <Button
                      onClick={handleCopiarEnlace}
                      variant="outline"
                      className="p-2.5"
                      aria-label="Copiar enlace"
                    >
                      <Copy className="w-5 h-5" aria-hidden="true" />
                    </Button>
                  </div>
                  <p className="text-xs text-slate-400 mt-2">
                    {linkVencido
                      ? 'El enlace expiró. Generá uno nuevo.'
                      : `Expira en aproximadamente ${TOKEN_TTL_MINUTES} minutos.`}
                  </p>

                  {/* Comando alternativo para pegar manualmente en el chat */}
                  <div className="mt-3 flex gap-2">
                    <span className="text-xs text-slate-500">O enviá en el chat:</span>
                    <div className="flex-1 flex gap-2">
                      <Input
                        value={tokenDeEnlace() ? `/start ${tokenDeEnlace()}` : ''}
                        readOnly
                        className="flex-1 text-sm break-all"
                      />
                      <Button
                        onClick={handleCopiarComando}
                        disabled={!tokenDeEnlace()}
                        variant="outline"
                        className="p-2.5"
                        aria-label="Copiar comando"
                      >
                        <Copy className="w-5 h-5" aria-hidden="true" />
                      </Button>
                    </div>
                  </div>
                </div>

                <div className="grid gap-3 md:grid-cols-2">
                  <Button
                    onClick={handleAbrirEnTelegram}
                    disabled={linkVencido}
                    className="flex items-center justify-center gap-2"
                  >
                    <ExternalLink className="w-4 h-4 shrink-0" aria-hidden="true" />
                    Abrir en Telegram
                  </Button>
                  <Button
                    onClick={handleVerificar}
                    disabled={verificandoManual}
                    variant="outline"
                  >
                    {verificandoManual ? 'Verificando...' : 'Verificar vinculación'}
                  </Button>
                </div>

                <div className="flex gap-2">
                  <Button
                    onClick={handleGenerarEnlace}
                    disabled={actionLoading === 'generando'}
                    variant="outline"
                  >
                    Regenerar enlace
                  </Button>
                  {linkVencido && (
                    <span className="text-xs text-red-400 mt-0.5">
                      Enlace vencido
                    </span>
                  )}
                </div>
              </div>
            )}

            {/* Estado C: Vinculado */}
            {!botNoConfigurado && vinculado && (
              <>
                <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3">
                  <div className="flex items-center gap-2">
                    <span className="inline-flex items-center rounded-full bg-emerald-500/20 px-3 py-1 text-xs font-semibold text-emerald-400 border border-emerald-500/30">
                      Cuenta vinculada
                    </span>
                    {status?.chat_id_telegram && (
                      <span className="text-xs text-slate-500">
                        Chat: {enmascararChatId(status.chat_id_telegram)}
                      </span>
                    )}
                  </div>
                  <div className="flex gap-2 w-full sm:w-auto">
                    <Button
                      onClick={handleEnviarPrueba}
                      disabled={actionLoading === 'prueba'}
                      className="w-full sm:w-auto"
                    >
                      {actionLoading === 'prueba' ? 'Enviando...' : 'Enviar notificación de prueba'}
                    </Button>
                    <Button
                      onClick={handleDesvincular}
                      disabled={actionLoading === 'desvinculando'}
                      variant="outline"
                      className="w-full sm:w-auto text-red-400 border-red-500/30 hover:bg-red-500/10"
                    >
                      Desvincular cuenta
                    </Button>
                  </div>
                </div>
                {testFeedback && (
                  <p
                    className={cn(
                      'mt-3 text-sm',
                      testFeedback.type === 'ok'
                        ? 'text-emerald-400'
                        : 'text-red-400',
                    )}
                  >
                    {testFeedback.msg}
                  </p>
                )}
              </>
            )}

            {/* Feedback para estados A/B */}
            {testFeedback && !vinculado && (
              <p
                className={cn(
                  'text-sm',
                  testFeedback.type === 'ok'
                    ? 'text-emerald-400'
                    : 'text-red-400',
                )}
              >
                {testFeedback.msg}
              </p>
            )}
          </div>
        </CardContent>
      </Card>

      {/* Card inferior: ¿Qué notificaciones recibirás? */}
      <Card className={CARD_SURFACE}>
        <CardContent className="p-5 sm:p-6">
          <div className="flex items-start gap-3">
            <Send className="w-6 h-6 text-emerald-400 flex-shrink-0 mt-0.5" aria-hidden="true" />
            <div className="flex-1">
              <CardTitle className="text-white">
                ¿Qué notificaciones vas a recibir?
              </CardTitle>
              <p className="text-sm text-slate-400 mt-1">
                Alertas en tiempo real de tus equipos favoritos.
              </p>
            </div>
          </div>
          <div className="mt-5 grid gap-4 md:grid-cols-3">
            <div className="rounded-lg bg-slate-800/50 border border-slate-700 p-4">
              <div className="text-slate-400 text-xs mb-2 uppercase tracking-wider font-semibold">
                Inicio de partido
              </div>
              <p className="text-sm text-slate-300">
                Cuando tu equipo favorito empiece a jugar
              </p>
            </div>
            <div className="rounded-lg bg-slate-800/50 border border-slate-700 p-4">
              <div className="text-slate-400 text-xs mb-2 uppercase tracking-wider font-semibold">
                Goles
              </div>
              <p className="text-sm text-slate-300">
                Cada gol con el marcador actualizado y el minuto
              </p>
            </div>
            <div className="rounded-lg bg-slate-800/50 border border-slate-700 p-4">
              <div className="text-slate-400 text-xs mb-2 uppercase tracking-wider font-semibold">
                Resultado final
              </div>
              <p className="text-sm text-slate-300">
                El marcador final cuando termine el partido
              </p>
            </div>
          </div>
        </CardContent>
      </Card>
    </section>
  );
}
