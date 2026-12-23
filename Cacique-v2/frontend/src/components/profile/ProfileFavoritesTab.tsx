'use client';

import { useCallback, useEffect, useState } from 'react';
import { Heart, Users, Bell, Trash2 } from 'lucide-react';
import { useAuth } from '@/lib/auth-context';
import { useFavorites } from '@/lib/favorites-context';
import { api } from '@/lib/api';
import type { FavoriteTeam, TipoAlertaUpdate } from '@/lib/types';
import { Button } from '@/components/ui/button';
import { Card, CardContent } from '@/components/ui/card';
import { Select } from '@/components/ui/select';
import { cn } from '@/lib/utils';

type AlertLabel = Record<string, string>;

const ALERTA_LABELS: AlertLabel = {
  todos: 'Todos los eventos',
  gol: 'Solo goles',
  tarjeta: 'Tarjetas',
  inicio_fin: 'Inicio y fin',
  probabilidad: 'Cambios de probabilidad',
};

const LEGACY_TO_MODERN: Record<string, string> = {
  inicio: 'inicio_fin',
  final: 'inicio_fin',
};

const CARD_SURFACE = 'bg-slate-950/65 backdrop-blur-md border border-white/[0.08] rounded-xl';

interface ProfileFavoritesTabProps {
  onSwitchToTelegram?: () => void;
}

export function ProfileFavoritesTab({ onSwitchToTelegram }: ProfileFavoritesTabProps) {
  const { user } = useAuth();
  const { refreshFavoritesCount, adjustFavoriteCount } = useFavorites();
  const [favoritos, setFavoritos] = useState<FavoriteTeam[]>([]);
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState<Set<number>>(new Set());
  const [removing, setRemoving] = useState<Set<number>>(new Set());
  const [feedback, setFeedback] = useState<Map<number, { type: 'ok' | 'error'; msg: string }>>(
    new Map(),
  );

  const isAuthenticated = !!user;

  const fetchFavoritos = useCallback(async () => {
    if (!isAuthenticated) {
      setLoading(false);
      return;
    }
    setLoading(true);
    try {
      const data = await api.getFavorites();
      setFavoritos(data.equipos);
    } catch {
      setFavoritos([]);
    } finally {
      setLoading(false);
    }
  }, [isAuthenticated]);

  useEffect(() => {
    void Promise.resolve().then(() => fetchFavoritos());
  }, [fetchFavoritos]);

  const handleTipoAlertaChange = async (fav: FavoriteTeam, value: string) => {
    const moderno = (LEGACY_TO_MODERN[value] ?? value) as TipoAlertaUpdate['tipo_alerta'];
    setSaving((prev) => new Set([...prev, fav.id_equipo]));
    setFeedback((prev) => new Map(prev));
    try {
      await api.updateTipoAlerta(fav.id_equipo, { tipo_alerta: moderno });
      setFavoritos((prev) =>
        prev.map((f) =>
          f.id_equipo === fav.id_equipo ? { ...f, tipo_alerta: moderno } : f,
        ),
      );
      setFeedback((prev) => {
        const next = new Map(prev);
        next.set(fav.id_equipo, { type: 'ok', msg: 'Alerta actualizada' });
        return next;
      });
      setTimeout(() => setFeedback((prev) => { const n = new Map(prev); n.delete(fav.id_equipo); return n; }), 2000);
    } catch {
      setFeedback((prev) => {
        const next = new Map(prev);
        next.set(fav.id_equipo, { type: 'error', msg: 'Error al actualizar' });
        return next;
      });
    } finally {
      setSaving((prev) => { const n = new Set(prev); n.delete(fav.id_equipo); return n; });
    }
  };

  const handleRemove = async (fav: FavoriteTeam) => {
    setRemoving((prev) => new Set([...prev, fav.id_equipo]));
    try {
      await api.removeFavorite(fav.id_equipo);
      setFavoritos((prev) => prev.filter((f) => f.id_equipo !== fav.id_equipo));
      adjustFavoriteCount(-1);
      await refreshFavoritesCount();
    } catch {
      await refreshFavoritesCount();
    } finally {
      setRemoving((prev) => { const n = new Set(prev); n.delete(fav.id_equipo); return n; });
    }
  };

  const equipoIniciales = (nombre: string) =>
    nombre
      .split(' ')
      .map((p) => p[0])
      .slice(0, 2)
      .join('')
      .toUpperCase();

  const tipoAlertaMostrar = (valor: string) => {
    const moderno = LEGACY_TO_MODERN[valor] ?? valor;
    return ALERTA_LABELS[moderno] ?? valor;
  };

  return (
    <section className="space-y-6">
      {/* Cabecera */}
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4">
        <div className="flex items-center gap-2">
          <Heart className="w-6 h-6 text-emerald-400" aria-hidden="true" />
          <h2 className="text-xl font-bold text-white">
            Equipos favoritos ({favoritos.length})
          </h2>
        </div>
        <a
          href="/teams"
          className={cn(
            'text-sm border border-slate-700 text-slate-300 hover:text-white hover:bg-slate-800/50 px-3 py-1.5 rounded-lg transition-colors',
            !isAuthenticated && 'opacity-50 pointer-events-none',
          )}
        >
          Agregar equipo
        </a>
      </div>

      {/* Estado cargando */}
      {loading && (
        <div className="grid gap-4 md:grid-cols-2 lg:grid-cols-3 xl:grid-cols-4">
          {[...Array(2)].map((_, i) => (
            <Card key={i} className={CARD_SURFACE}>
              <CardContent className="pt-6">
                <div className="flex items-center gap-4 mb-4">
                  <span className="w-14 h-14 rounded-full bg-slate-800 animate-pulse" />
                  <div className="flex-1 space-y-2">
                    <span className="h-5 w-32 bg-slate-800 rounded animate-pulse" />
                    <span className="h-4 w-24 bg-slate-800 rounded animate-pulse" />
                  </div>
                </div>
                <span className="h-4 w-16 bg-slate-800 rounded animate-pulse" />
              </CardContent>
            </Card>
          ))}
        </div>
      )}

      {/* Estado vacío */}
      {!loading && favoritos.length === 0 && (
        <Card className={CARD_SURFACE}>
          <CardContent className="text-center py-12">
            <Users className="w-12 h-12 text-slate-500 mx-auto mb-4" aria-hidden="true" />
            <h3 className="text-white font-semibold mb-2">Sin equipos favoritos</h3>
            <p className="text-slate-400 text-sm mb-6 max-w-xs mx-auto">
              Aún no has agregado ningún equipo a tus favoritos. Los partidos de
              tus equipos favoritos aparecerán aquí.
            </p>
            <a
              href="/teams"
              className="bg-emerald-500 hover:bg-emerald-400 text-slate-950 px-4 py-2 rounded-lg text-sm font-semibold transition-colors"
            >
              + Explorar equipos
            </a>
          </CardContent>
        </Card>
      )}

      {/* Estado con equipos */}
      {!loading && favoritos.length > 0 && (
        <div className="space-y-3">
          {favoritos.map((fav) => {
            const feedbackMsg = feedback.get(fav.id_equipo);
            const tipoModerno = LEGACY_TO_MODERN[fav.tipo_alerta] ?? fav.tipo_alerta;
            return (
              <Card
                key={fav.id_equipo}
                className={cn(
                  CARD_SURFACE,
                  saving.has(fav.id_equipo) || removing.has(fav.id_equipo)
                    ? 'opacity-60 pointer-events-none'
                    : '',
                )}
              >
                <CardContent className="p-4">
                  <div className="flex items-center gap-4">
                    <div className="relative flex-shrink-0">
                      <img
                        src={fav.escudo_url ?? ''}
                        alt={fav.nombre}
                        loading="lazy"
                        width={48}
                        height={48}
                        className="w-12 h-12 rounded-full object-cover bg-slate-800 border border-slate-700"
                        onError={(e) => {
                          const target = e.target as HTMLImageElement;
                          target.style.display = 'none';
                        }}
                      />
                      {!fav.escudo_url && (
                        <div className="w-12 h-12 rounded-full bg-slate-800 border border-slate-700 flex items-center justify-center text-xs font-bold text-slate-300">
                          {equipoIniciales(fav.nombre)}
                        </div>
                      )}
                    </div>
                    <div className="flex-1 min-w-0">
                      <h3 className="font-semibold text-white truncate">{fav.nombre}</h3>
                      {(() => {
                        const partes: string[] = [];
                        if (fav.pais && fav.pais !== fav.nombre) partes.push(fav.pais);
                        if (
                          fav.estadio &&
                          fav.estadio !== fav.nombre &&
                          fav.estadio !== fav.pais
                        ) {
                          partes.push(fav.estadio);
                        }
                        return partes.length > 0 ? (
                          <p className="text-xs text-slate-400 truncate">
                            {partes.join(' · ')}
                          </p>
                        ) : null;
                      })()}
                    </div>
                    <div className="flex items-center gap-2 min-w-0">
                      <Select
                        options={[
                          { value: 'todos', label: 'Todos los eventos' },
                          { value: 'gol', label: 'Solo goles' },
                          { value: 'tarjeta', label: 'Tarjetas' },
                          { value: 'inicio_fin', label: 'Inicio y fin' },
                          { value: 'probabilidad', label: 'Cambios de probabilidad' },
                        ]}
                        value={tipoModerno}
                        disabled={saving.has(fav.id_equipo)}
                        onChange={(e) => handleTipoAlertaChange(fav, e.target.value)}
                        className="w-[150px] text-sm"
                      />
                      <span
                        className={cn(
                          'text-xs px-2 py-0.5 rounded border whitespace-nowrap shrink-0',
                          feedbackMsg?.type === 'ok'
                            ? 'bg-emerald-500/10 border-emerald-500/30 text-emerald-400'
                            : feedbackMsg?.type === 'error'
                              ? 'bg-red-500/10 border-red-500/30 text-red-400'
                              : 'bg-slate-800 border-slate-700 text-slate-400',
                        )}
                      >
                        {feedbackMsg?.msg ?? tipoAlertaMostrar(fav.tipo_alerta)}
                      </span>
                      <button
                        type="button"
                        onClick={() => handleRemove(fav)}
                        disabled={removing.has(fav.id_equipo)}
                        className="ml-2 p-1.5 text-slate-500 hover:text-red-400 hover:bg-red-500/10 rounded-lg transition-colors disabled:opacity-50"
                        aria-label="Quitar de favoritos"
                      >
                        <Trash2 className="w-5 h-5" />
                      </button>
                    </div>
                  </div>
                </CardContent>
              </Card>
            );
          })}
        </div>
      )}

      {/* Card inferior: Notificaciones por Telegram (siempre visible) */}
      <Card className={CARD_SURFACE}>
        <CardContent className="p-5">
          <div className="flex items-start gap-3">
            <Bell className="w-6 h-6 text-emerald-400 flex-shrink-0 mt-0.5" aria-hidden="true" />
            <div className="flex-1">
              <h3 className="font-semibold text-white">Notificaciones por Telegram</h3>
              <p className="text-sm text-slate-400 mt-1">
                Vinculá tu cuenta para recibir alertas en tiempo real de tus
                equipos favoritos.
              </p>
            </div>
          </div>
          {onSwitchToTelegram && (
            <Button
              className="mt-4 w-fit inline-flex items-center gap-2 px-4 py-2"
              onClick={onSwitchToTelegram}
              variant="outline"
            >
              Configurar en pestaña Telegram
            </Button>
          )}
        </CardContent>
      </Card>
    </section>
  );
}
