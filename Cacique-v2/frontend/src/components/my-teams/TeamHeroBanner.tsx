'use client';

import { Star } from 'lucide-react';
import type { FavoriteTeam } from '@/lib/types';

type TeamHeroBannerProps = {
  team: FavoriteTeam;
  onRemove: () => void;
};

const gradientFor = (nombre: string): string => {
  // Tinte determinístico sin librerías externas ni canvas
  let hash = 0;
  for (let i = 0; i < nombre.length; i++) {
    hash = nombre.charCodeAt(i) + ((hash << 5) - hash);
  }
  const h = Math.abs(hash) % 360;
  return `linear-gradient(135deg, hsl(${h}, 40%, 12%), hsl(${(h + 40) % 360}, 35%, 16%))`;
};

const initials = (nombre: string) =>
  nombre
    .split(' ')
    .map((p) => p[0])
    .join('')
    .toUpperCase()
    .slice(0, 2);

export default function TeamHeroBanner({
  team,
  onRemove,
}: TeamHeroBannerProps) {
  const nombreLower = team.nombre.toLowerCase();

  return (
    <section className="rounded-2xl p-5 md:p-6 relative overflow-hidden" style={{ background: gradientFor(team.nombre) }}>
      {/* Marca de agua: escudo grande semitransparente a la derecha */}
      {team.escudo_url && (
        <img
          src={team.escudo_url}
          alt=""
          loading="lazy"
          className="absolute right-0 top-0 h-full w-auto max-w-[45%] object-contain opacity-10 pointer-events-none -translate-y-4"
        />
      )}

      <div className="relative z-10 flex flex-col md:flex-row md:items-center gap-4">
        <div className="flex-shrink-0">
          {team.escudo_url ? (
            <img
              src={team.escudo_url}
              alt={team.nombre}
              loading="lazy"
              className="w-16 h-16 rounded-xl object-contain drop-shadow-lg"
            />
          ) : (
            <div className="w-16 h-16 rounded-xl bg-white/10 flex items-center justify-center text-slate-400 text-xl font-bold">
              {initials(team.nombre)}
            </div>
          )}
        </div>

        <div className="flex-1 min-w-0">
          <div className="flex items-center gap-2 mb-1">
            <h2 className="text-2xl font-bold text-white leading-tight">{team.nombre}</h2>
            <button
              onClick={onRemove}
              className="text-amber-400 hover:text-amber-300 transition-colors"
              aria-label="Quitar de favoritos"
            >
              <Star className="w-5 h-5 fill-amber-500" />
            </button>
          </div>
          <div className="flex items-center gap-2 text-sm text-slate-300">
            {team.pais && team.pais.toLowerCase() !== nombreLower && (
              <span className="flex items-center gap-1">🌎 {team.pais}</span>
            )}
            {team.estadio && team.estadio.toLowerCase() !== nombreLower && (
              <span className="flex items-center gap-1">🏟️ {team.estadio}</span>
            )}
          </div>
        </div>
      </div>
    </section>
  );
}
