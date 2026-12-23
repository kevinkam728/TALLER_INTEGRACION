'use client';

import { useCallback, useEffect, useState } from 'react';
import { Loader2 } from 'lucide-react';
import { api } from '@/lib/api';
import { useAuth } from '@/lib/auth-context';
import { useFavorites } from '@/lib/favorites-context';
import type { FavoriteTeam, TeamOverview, TelegramStatusDTO } from '@/lib/types';
import FavoriteTeamsStrip from '@/components/my-teams/FavoriteTeamsStrip';
import TelegramBanner from '@/components/my-teams/TelegramBanner';
import TeamHeroBanner from '@/components/my-teams/TeamHeroBanner';
import TeamMatchesCards from '@/components/my-teams/TeamMatchesCards';
import TeamStandingsAndNews from '@/components/my-teams/TeamStandingsAndNews';

function Skeleton() {
  return (
    <div className="h-24 w-full bg-gradient-to-r from-slate-800/50 via-slate-700/50 to-slate-800/50 rounded-xl animate-pulse" />
  );
}

function SkeletonMatch() {
  return (
    <div className="flex items-center gap-3 px-3 py-2.5 bg-slate-900/50 border border-slate-800 rounded-lg mb-2">
      <div className="w-7 h-7 bg-slate-700/50 rounded" />
      <div className="flex-1 space-y-1">
        <div className="h-3 w-3/4 bg-slate-700/50 rounded" />
        <div className="h-2 w-1/2 bg-slate-700/50 rounded" />
      </div>
      <div className="w-24">
        <div className="h-3 bg-slate-700/50 rounded mb-1" />
        <div className="h-2 w-1/3 bg-slate-700/50 rounded" />
      </div>
    </div>
  );
}

export default function MyTeamsPage() {
  const { user, isAuthenticated, isLoading } = useAuth();
  const { refreshFavoritesCount, adjustFavoriteCount } = useFavorites();
  const [teams, setTeams] = useState<FavoriteTeam[]>([]);
  const [selectedId, setSelectedId] = useState<number | null>(null);
  const [telegramStatus, setTelegramStatus] = useState<TelegramStatusDTO | null>(null);
  const [overview, setOverview] = useState<TeamOverview | null>(null);
  const [overviewLoading, setOverviewLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async () => {
    try {
      const favsRes = await api.getFavorites();
      setTeams(favsRes.equipos);
      if (favsRes.equipos.length > 0) setSelectedId(favsRes.equipos[0].id_equipo);

      const status = await api.getTelegramStatus();
      setTelegramStatus(status);
    } catch {
      setError('No se pudo cargar los favoritos.');
    }
  }, []);

  useEffect(() => {
    if (!isLoading && isAuthenticated) {
      load();
    }
  }, [isLoading, isAuthenticated, load]);

  // Cargar overview del equipo seleccionado
  useEffect(() => {
    if (!selectedId) {
      setOverview(null);
      return;
    }
    setOverviewLoading(true);
    api.getTeamOverview(selectedId)
      .then(setOverview)
      .catch(() => setOverview(null))
      .finally(() => setOverviewLoading(false));
  }, [selectedId]);

  const handleRemove = async (id: number) => {
    try {
      await api.removeFavorite(id);
      adjustFavoriteCount(-1);
      await refreshFavoritesCount();
      const remaining = teams.filter((t) => t.id_equipo !== id);
      setTeams(remaining);
      setSelectedId(remaining.length > 0 ? remaining[0].id_equipo : null);
    } catch {
      setError('No se pudo quitar el equipo de favoritos.');
    }
  };

  if (isLoading || !isAuthenticated) {
    return (
      <div className="min-h-screen bg-slate-950 flex items-center justify-center p-4">
        {isLoading ? (
          <p className="text-slate-400 text-sm">Cargando Mis Equipos…</p>
        ) : (
          <div className="bg-slate-900 border border-slate-800 rounded-2xl p-8 max-w-sm w-full shadow-2xl">
            <h2 className="text-white font-bold text-lg mb-2">Iniciá sesión</h2>
            <p className="text-slate-400 text-sm mb-6">
              Necesitás una sesión para ver Mis Equipos.
            </p>
            <a
              href="/login?next=/my-teams"
              className="inline-flex items-center justify-center px-4 py-2 rounded-lg bg-emerald-600 text-white font-medium hover:bg-emerald-500 transition-colors"
            >
              Ir al login
            </a>
          </div>
        )}
      </div>
    );
  }

  const selected = teams.find((t) => t.id_equipo === selectedId);

  if (teams.length === 0) {
    return (
      <div className="min-h-screen bg-slate-950/900 text-slate-200">
        <div className="max-w-6xl mx-auto px-4 py-6">
          <h1 className="text-xl font-bold text-white mb-1">Mis Equipos</h1>
          <p className="text-slate-400 text-sm mb-6">
            Tus equipos seguidos: próximos partidos, resultados, posiciones y actualidad.
          </p>
          <div className="bg-slate-900 border border-slate-800 rounded-2xl p-8 text-center">
            <h2 className="text-white font-bold mb-2">Aún no tenés equipos favoritos</h2>
            <p className="text-slate-400 text-sm mb-6">
              Agregá equipos desde{' '}
              <a href="/teams" className="text-emerald-400 hover:underline">
                Equipos
              </a>
              y volverán acá.
            </p>
            <a
              href="/teams"
              className="inline-flex items-center justify-center px-4 py-2 rounded-lg bg-emerald-600 text-white font-medium hover:bg-emerald-500 transition-colors"
            >
              Explorar equipos
            </a>
          </div>
        </div>
      </div>
    );
  }

  return (
    <div className="min-h-screen bg-slate-950/900 text-slate-200">
      <div className="max-w-6xl mx-auto px-4 py-6">
        <div className="flex items-center gap-3 mb-6">
          <h1 className="text-xl font-bold text-white">Mis Equipos</h1>
          <span className="text-xs bg-emerald-900/30 text-emerald-400 px-2 py-0.5 rounded border border-emerald-500/30">
            {teams.length} favorito{teams.length !== 1 ? 's' : ''}
          </span>
        </div>

        <p className="text-sm text-slate-400 mb-6">
          Tus equipos seguidos: próximos partidos, resultados, posiciones y actualidad.
        </p>

        <FavoriteTeamsStrip
          teams={teams}
          selectedId={selectedId ?? null}
          onSelect={setSelectedId}
        />

        {selected && (
          <div className="mt-6">
            <TelegramBanner telegramStatus={telegramStatus} />
            <TeamHeroBanner team={selected} onRemove={() => handleRemove(selected.id_equipo)} />

            <div className="mt-6 grid grid-cols-1 lg:grid-cols-3 gap-5">
              <div className="lg:col-span-2">
                {overviewLoading ? (
                  <div className="space-y-3">{[1, 2, 3].map((i) => <SkeletonMatch key={i} />)}</div>
                ) : (
                  <TeamMatchesCards
                    proximos_partidos={overview?.proximos_partidos ?? []}
                    ultimos_resultados={overview?.ultimos_resultados ?? []}
                  />
                )}
              </div>
              <div className="lg:col-span-1">
                {overviewLoading ? (
                  <div className="space-y-4">
                    <Skeleton />
                    <Skeleton />
                  </div>
                ) : (
                  <TeamStandingsAndNews
                    posicion={overview?.posicion_actual ?? null}
                    noticias={overview?.noticias ?? []}
                  />
                )}
              </div>
            </div>
          </div>
        )}
      </div>
    </div>
  );
}
