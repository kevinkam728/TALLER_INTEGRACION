'use client';

import { useMemo, useState } from 'react';
import { Star } from 'lucide-react';
import type { FavoriteTeam } from '@/lib/types';

type FavoriteTeamsStripProps = {
  teams: FavoriteTeam[];
  selectedId: number | null;
  onSelect: (id: number) => void;
};

const paisValido = (pais: string | null | undefined, nombre: string) => {
  if (!pais) return false;
  return pais.trim().toLowerCase() !== nombre.trim().toLowerCase();
};

const initials = (nombre: string) =>
  nombre
    .split(' ')
    .map((p) => p[0])
    .join('')
    .toUpperCase()
    .slice(0, 2);

export default function FavoriteTeamsStrip({
  teams,
  selectedId,
  onSelect,
}: FavoriteTeamsStripProps) {
  const [query, setQuery] = useState('');
  const showSearch = teams.length > 6;

  const filtered = useMemo(() => {
    const q = query.toLowerCase().trim();
    if (!q) return teams;
    return teams.filter((t) => t.nombre.toLowerCase().includes(q));
  }, [teams, query]);

  return (
    <section className="bg-slate-950 border-b border-slate-800 py-4">
      <div className="max-w-6xl mx-auto px-4">
        {showSearch && (
          <div className="flex justify-end mb-3">
            <input
              className="w-64 bg-slate-900 border border-slate-700 rounded-lg px-3 py-2 text-sm text-white focus:outline-none focus:border-emerald-400"
              placeholder="Buscar equipo…"
              value={query}
              onChange={(e) => setQuery(e.target.value)}
            />
          </div>
        )}
        <div className="flex gap-3 overflow-x-auto pb-2 scrollbar-hide -mx-4 px-4">
          {filtered.map((t) => {
            const active = t.id_equipo === selectedId;
            return (
              <button
                key={t.id_equipo}
                onClick={() => onSelect(t.id_equipo)}
                className={`relative shrink-0 w-28 flex flex-col items-center gap-1.5 rounded-xl border p-1.5 transition-colors ${
                  active
                    ? 'border-emerald-500 bg-emerald-500/10'
                    : 'border-transparent bg-slate-900/50 hover:border-slate-600'
                }`}
              >
                <Star
                  className="absolute top-2.5 right-2.5 w-4 h-4 text-amber-400 fill-amber-400"
                />
                <div className="relative z-10">
                  {t.escudo_url ? (
                    <img
                      src={t.escudo_url}
                      alt={t.nombre}
                      loading="lazy"
                      className="w-12 h-12 rounded-lg bg-slate-800 object-contain p-1"
                    />
                  ) : (
                    <div className="w-12 h-12 rounded-lg bg-slate-800 flex items-center justify-center text-slate-500 text-sm font-bold">
                      {initials(t.nombre)}
                    </div>
                  )}
                </div>
                <span
                  className="text-xs font-semibold text-white leading-tight"
                  title={t.nombre}
                >
                  {t.nombre}
                </span>
                {paisValido(t.pais, t.nombre) && (
                  <span className="text-[10px] text-slate-400 uppercase tracking-wider">
                    {t.pais}
                  </span>
                )}
              </button>
            );
          })}
        </div>
      </div>
    </section>
  );
}
