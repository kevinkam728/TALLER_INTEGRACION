'use client';

import { useState, useEffect, useCallback, useMemo, useRef } from 'react';
import { createPortal } from 'react-dom';
import { api } from '@/lib/api';
import { useAuth } from '@/lib/auth-context';
import { useFavorites } from '@/lib/favorites-context';
import type { TeamBasic, FavoriteTeam } from '@/lib/types';
import { Card, CardContent } from '@/components/ui/card';
import { Button } from '@/components/ui/button';
import { Avatar } from '@/components/ui/avatar';
import { Skeleton } from '@/components/ui/skeleton';
import { cn } from '@/lib/utils';
import { Star, Search, X, SearchX, LogIn, UserPlus } from 'lucide-react';

const normalize = (str: string) =>
  str.normalize('NFD').replace(/[\u0300-\u036f]/g, '').toLowerCase().trim();

export default function TeamsPage() {
  const { isAuthenticated } = useAuth();
  const { favoriteCount, adjustFavoriteCount, refreshFavoritesCount } = useFavorites();
  const [teams, setTeams] = useState<TeamBasic[]>([]);
  const [favorites, setFavorites] = useState<FavoriteTeam[]>([]);
  const [loading, setLoading] = useState(true);
  const [favoritesLoading, setFavoritesLoading] = useState(false);
  const [searchQuery, setSearchQuery] = useState('');
  const [error, setError] = useState<string | null>(null);
  const [showLoginModal, setShowLoginModal] = useState(false);
  const [mounted, setMounted] = useState(false);
  const inputRef = useRef<HTMLInputElement>(null);
  const LIMIT = 1000;

  const fetchTeams = useCallback(async () => {
    try {
      setError(null);
      setLoading(true);
      const data = await api.getTeams({ limit: LIMIT });
      setTeams(data.equipos);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Error al cargar equipos');
    } finally {
      setLoading(false);
    }
  }, []);

  const fetchFavorites = useCallback(async () => {
    if (!isAuthenticated) return;
    setFavoritesLoading(true);
    try {
      const data = await api.getFavorites();
      setFavorites(data.equipos);
    } catch (err) {
      console.error('Failed to fetch favorites:', err);
    } finally {
      setFavoritesLoading(false);
    }
  }, [isAuthenticated]);

  const toggleFavorite = async (team: TeamBasic) => {
    if (!isAuthenticated) {
      setShowLoginModal(true);
      return;
    }
    const isFav = favorites.some(f => f.id_equipo === team.id_equipo);
    try {
      if (isFav) {
        await api.removeFavorite(team.id_equipo);
        setFavorites(prev => prev.filter(f => f.id_equipo !== team.id_equipo));
        adjustFavoriteCount(-1);
      } else {
        await api.addFavorite(team.id_equipo, { tipo_alerta: 'todos' });
        const newFav = await api.getFavorites();
        setFavorites(newFav.equipos);
        adjustFavoriteCount(1);
      }
    } catch (err) {
      console.error('Failed to toggle favorite:', err);
      await refreshFavoritesCount();
    }
  };

  useEffect(() => {
    fetchTeams();
  }, [fetchTeams]);

  useEffect(() => {
    setMounted(true);
  }, []);

  // Búsqueda instantánea en el cliente sobre el listado completo ya cargado
  const favoriteIds = useMemo(() => new Set(favorites.map(f => f.id_equipo)), [favorites]);

  const normalizedQuery = useMemo(() => normalize(searchQuery), [searchQuery]);

  const filteredTeams = useMemo(() => {
    let result = teams.filter(team => {
      if (!normalizedQuery) return true;
      const haystack = [
        team.nombre,
        team.pais,
        team.estadio,
        team.director_tecnico,
      ]
        .filter((v): v is string => Boolean(v))
        .map((v) => normalize(v))
        .join(' ');
      return haystack.includes(normalizedQuery);
    });
    return result;
  }, [teams, favoriteIds, normalizedQuery]);

  const handleInputChange = (e: React.ChangeEvent<HTMLInputElement>) => {
    setSearchQuery(e.target.value);
  };

  const handleClear = () => {
    setSearchQuery('');
    inputRef.current?.focus();
  };

  const totalTeams = teams.length;
  const hasActiveSearch = searchQuery.length > 0;

  // Soporte de teclado global: Escape limpia búsqueda, / enfoca el buscador
  useEffect(() => {
    const handleGlobalKeyDown = (e: KeyboardEvent) => {
      const target = e.target as HTMLElement;

      if (e.key === 'Escape') {
        e.preventDefault();
        if (showLoginModal) {
          setShowLoginModal(false);
        } else if (searchQuery) {
          handleClear();
        }
      }
      if (
        e.key === '/' &&
        target.tagName !== 'INPUT' &&
        target.tagName !== 'TEXTAREA' &&
        target.tagName !== 'SELECT' &&
        !target.isContentEditable
      ) {
        e.preventDefault();
        inputRef.current?.focus();
      }
    };

    document.addEventListener('keydown', handleGlobalKeyDown);
    return () => document.removeEventListener('keydown', handleGlobalKeyDown);
  }, [searchQuery]);

  return (
    <div className="space-y-6">
      {/* Header */}
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold text-white">Equipos</h1>
          <p className="text-slate-400 mt-1">
            Explorá los clubes y gestioná tus favoritos
          </p>
        </div>
      </div>

      {/* Toolbar integrada: buscador protagonista a ancho completo */}
      <div
        className={cn(
          'rounded-2xl bg-slate-900/75 backdrop-blur-sm border border-slate-800/80 p-2.5',
        )}
      >
        <div className="flex-1 min-w-0 relative">
          <div className="absolute left-3 top-1/2 -translate-y-1/2 flex items-center text-slate-400 pointer-events-none">
            <Search className="w-4 h-4" aria-hidden="true" />
          </div>
          <input
            ref={inputRef}
            type="text"
            placeholder="Buscar equipo (ej. River, Milan, Arsenal)..."
            value={searchQuery}
            onChange={handleInputChange}
            className={cn(
              'bg-slate-950/80 border border-slate-800 rounded-xl h-10 pl-10 pr-20 text-sm text-slate-100',
              'placeholder:text-slate-500 focus:outline-none focus:border-emerald-500/60',
              'focus:ring-2 focus:ring-emerald-500/15 transition-all',
              'w-full',
            )}
          />
          {hasActiveSearch && (
            <button
              type="button"
              onClick={handleClear}
              className="absolute right-3 top-1/2 -translate-y-1/2 text-slate-400 hover:text-white transition-colors"
              aria-label="Limpiar búsqueda"
            >
              <X className="w-4 h-4" />
            </button>
          )}
          {!hasActiveSearch && (
            <span className="absolute right-4 top-1/2 -translate-y-1/2 text-xs text-slate-600 hidden sm:block">
              <kbd className="px-1.5 py-0.5 rounded bg-slate-800 text-slate-400 border border-slate-700 font-mono">/</kbd>
            </span>
          )}
        </div>

        {/* Contador discreto de coincidencias (solo con búsqueda activa) */}
        {hasActiveSearch && (
          <span className="shrink-0 text-xs text-slate-400 tabular-nums whitespace-nowrap">
            {filteredTeams.length} de {totalTeams} equipos
          </span>
        )}
      </div>

      {/* Contenido de la grilla */}
      <div className="mt-4">
        {loading && filteredTeams.length === 0 ? (
          <div className="grid gap-4 md:grid-cols-2 lg:grid-cols-3 xl:grid-cols-4">
            {[...Array(8)].map((_, i) => (
              <Card key={i} className="bg-stadium">
                <CardContent className="pt-6">
                  <div className="flex items-center gap-4 mb-4">
                    <Skeleton variant="circular" className="w-14 h-14" />
                    <div className="flex-1 space-y-2">
                      <Skeleton className="h-5 w-32" />
                      <Skeleton className="h-4 w-24" />
                    </div>
                  </div>
                  <Skeleton className="h-4 w-16" />
                </CardContent>
              </Card>
            ))}
          </div>
        ) : filteredTeams.length === 0 && hasActiveSearch ? (
          <Card className="glass text-center py-14">
            <CardContent>
              <SearchX className="w-12 h-12 text-slate-500 mx-auto mb-4" />
              <h2 className="text-white font-semibold mb-2">
                No se encontraron equipos para «{searchQuery}»
              </h2>
              <p className="text-slate-400 text-sm mb-6">
                Probá con otro término o revisá la escritura.
              </p>
              <Button onClick={handleClear} size="sm">
                Limpiar búsqueda
              </Button>
            </CardContent>
          </Card>
        ) : filteredTeams.length === 0 ? (
          <Card className="glass text-center py-12">
            <CardContent>
              <p className="text-slate-400">No se encontraron equipos</p>
            </CardContent>
          </Card>
        ) : (
          <div className="grid gap-4 md:grid-cols-2 lg:grid-cols-3 xl:grid-cols-4">
            {filteredTeams.map((team, index) => (
              <TeamCard
                key={`${team.id_equipo}-${index}`}
                team={team}
                isFavorite={favoriteIds.has(team.id_equipo)}
                onToggleFavorite={toggleFavorite}
              />
            ))}
          </div>
        )}
      </div>

      {mounted && showLoginModal && document.body && (
        <FavoriteLoginModal onClose={() => setShowLoginModal(false)} />
      )}
    </div>
  );
}

function FavoriteLoginModal({ onClose }: { onClose: () => void }) {
  return createPortal(
    <div
      className="fixed inset-0 z-[100] flex items-center justify-center p-4"
      role="dialog"
      aria-modal="true"
      aria-labelledby="favorite-login-modal-title"
    >
      <div
        className="absolute inset-0 bg-slate-950/75 backdrop-blur-sm"
        onClick={onClose}
        aria-hidden="true"
      />
      <div
        className="relative z-10 w-full max-w-[380px] rounded-2xl bg-slate-900 border border-slate-700/70 ring-1 ring-white/5 p-7 shadow-2xl shadow-black/60"
        onClick={e => e.stopPropagation()}
      >
        <button
          type="button"
          onClick={onClose}
          className="absolute top-3.5 right-3.5 flex h-8 w-8 items-center justify-center rounded-lg text-slate-400 hover:bg-slate-800 hover:text-slate-100 transition-colors cursor-pointer"
          aria-label="Cerrar modal"
        >
          <X className="w-5 h-5" />
        </button>
        <div className="mx-auto mb-4 flex h-12 w-12 items-center justify-center rounded-2xl bg-amber-500/10 border border-amber-500/25">
          <Star className="h-6 w-6 text-amber-400 fill-amber-400/20" aria-hidden="true" />
        </div>
        <h2
          id="favorite-login-modal-title"
          className="text-center text-lg font-semibold tracking-tight text-slate-50 leading-snug text-balance"
        >
          Iniciá sesión para guardar favoritos
        </h2>
        <p className="mt-2 text-center text-sm leading-relaxed text-slate-400">
          Ingresá o creá tu cuenta para marcar equipos con estrella y seguirlos.
        </p>
        <div className="mt-6 flex flex-col gap-2.5">
          <button
            type="button"
            onClick={() => {
              onClose();
              window.location.href = '/login';
            }}
            className="flex h-11 w-full items-center justify-center gap-2 rounded-xl bg-emerald-500 hover:bg-emerald-400 text-sm font-semibold text-slate-950 transition-colors cursor-pointer"
          >
            <LogIn className="w-4 h-4" aria-hidden="true" />
            Iniciar sesión
          </button>
          <button
            type="button"
            onClick={() => {
              onClose();
              window.location.href = '/login?tab=register';
            }}
            className="flex h-11 w-full items-center justify-center gap-2 rounded-xl border border-slate-700/80 bg-slate-800/40 hover:bg-slate-800 hover:border-slate-600 text-sm font-medium text-slate-100 transition-colors cursor-pointer"
          >
            <UserPlus className="w-4 h-4" aria-hidden="true" />
            Crear cuenta
          </button>
        </div>
      </div>
    </div>,
    document.body!,
  );
}

function TeamCard({ 
  team, 
  isFavorite, 
  onToggleFavorite 
}: { 
  team: TeamBasic; 
  isFavorite: boolean; 
  onToggleFavorite: (team: TeamBasic) => void;
}) {
  return (
    <Card className="bg-stadium team-card group">
      <CardContent className="pt-4">
        <div className="flex items-start justify-between gap-3">
          <div className="flex items-center gap-3 flex-1 min-w-0">
            <Avatar src={team.escudo_url} fallback={team.nombre.slice(0, 3).toUpperCase()} size="lg" loading="lazy" />
            <div className="min-w-0">
              <h3 className="font-semibold text-white truncate">{team.nombre}</h3>
              <p className="text-xs text-slate-500 truncate">{team.pais || 'Sin país'}</p>
              {team.estadio && <p className="text-xs text-slate-600 truncate">{team.estadio}</p>}
              {team.director_tecnico && <p className="text-xs text-slate-600 truncate">DT: {team.director_tecnico}</p>}
            </div>
          </div>
          <div className="flex items-center gap-1 flex-shrink-0">
            <button
              type="button"
              onClick={e => {
                e.stopPropagation();
                e.preventDefault();
                onToggleFavorite(team);
              }}
              className={cn(
                'p-2 rounded-lg transition-colors',
                isFavorite
                  ? 'fill-amber-400 text-amber-400 bg-amber-500/10'
                  : 'text-slate-500 hover:text-amber-400 hover:bg-amber-500/10'
              )}
              aria-label={isFavorite ? 'Quitar de favoritos' : 'Agregar a favoritos'}
            >
              {isFavorite ? (
                <Star className="w-5 h-5 fill-current" />
              ) : (
                <Star className="w-5 h-5" />
              )}
            </button>
          </div>
        </div>
      </CardContent>
    </Card>
  );
}
