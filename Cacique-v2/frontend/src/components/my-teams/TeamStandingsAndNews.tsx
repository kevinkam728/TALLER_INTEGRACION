'use client';

import { Newspaper, Trophy } from 'lucide-react';
import type { NoticiaOverview, PosicionActual } from '@/lib/types';

type TeamStandingsProps = {
  posicion: PosicionActual | null | undefined;
};

function TeamStandings({ posicion }: TeamStandingsProps) {
  if (!posicion) {
    return (
      <div className="bg-slate-900 border border-slate-800 rounded-xl overflow-hidden">
        <div className="px-4 py-3 border-b border-slate-800">
          <div className="flex items-center gap-2">
            <Trophy className="w-4 h-4 text-slate-400" />
            <h3 className="text-xs font-bold text-white uppercase tracking-wider">
              Posición en la tabla
            </h3>
          </div>
        </div>
        <div className="p-6 text-center text-sm text-slate-500">
          Sin posición disponible en la tabla.
        </div>
      </div>
    );
  }

  const dgSign = (posicion.dg ?? 0) >= 0 ? '+' : '';

  return (
    <div className="bg-slate-900 border border-slate-800 rounded-xl overflow-hidden">
      <div className="px-4 py-3 border-b border-slate-800">
        <div className="flex items-center gap-2">
          <Trophy className="w-4 h-4 text-slate-400" />
          <h3 className="text-xs font-bold text-white uppercase tracking-wider">
            Posición en la tabla
          </h3>
        </div>
      </div>
      <div className="p-4">
        <div className="flex items-end justify-between gap-3 mb-2">
          <span className="text-3xl font-bold text-white">#{posicion.posicion ?? '—'}</span>
          <div className="text-right">
            <span className="text-emerald-400 font-bold tabular-nums">
              {posicion.pts ?? '—'} pts
            </span>
            <div className="text-xs text-slate-400 mt-0.5">
              {posicion.pj ?? '—'} PJ · DG {dgSign}{posicion.dg ?? '—'}
            </div>
          </div>
        </div>
        <div className="grid grid-cols-3 gap-2 mb-3">
          <div className="bg-slate-800/50 rounded-lg p-2 items-center text-center">
            <div className="text-xs font-mono text-emerald-400 tabular-nums">
              {posicion.g ?? '—'}
            </div>
            <div className="text-[10px] text-emerald-400 uppercase font-bold mt-0.5">
              G
            </div>
          </div>
          <div className="bg-slate-800/50 rounded-lg p-2 items-center text-center">
            <div className="text-xs font-mono text-slate-400 tabular-nums">
              {posicion.e ?? '—'}
            </div>
            <div className="text-[10px] text-slate-400 uppercase font-bold mt-0.5">
              E
            </div>
          </div>
          <div className="bg-slate-800/50 rounded-lg p-2 items-center text-center">
            <div className="text-xs font-mono text-rose-400 tabular-nums">
              {posicion.p ?? '—'}
            </div>
            <div className="text-[10px] text-rose-400 uppercase font-bold mt-0.5">
              P
            </div>
          </div>
        </div>
        <div className="grid grid-cols-2 gap-4 text-center text-xs text-slate-400">
          <div className="flex flex-col">
            <span className="text-slate-500">GF</span>
            <span className="font-mono text-white tabular-nums">
              {posicion.gf ?? '—'}
            </span>
          </div>
          <div className="flex flex-col">
            <span className="text-slate-500">GC</span>
            <span className="font-mono text-white tabular-nums">
              {posicion.gc ?? '—'}
            </span>
          </div>
        </div>
        <p className="text-[10px] text-slate-500 mt-3 text-center">
          {posicion.competicion ?? ''}
        </p>
      </div>
    </div>
  );
}

type TeamNewsProps = {
  noticias: NoticiaOverview[];
};

function TeamNews({ noticias }: TeamNewsProps) {
  return (
    <div className="bg-slate-900 border border-slate-800 rounded-xl overflow-hidden">
      <div className="px-4 py-3 border-b border-slate-800">
        <div className="flex items-center gap-2">
          <Newspaper className="w-4 h-4 text-slate-400" />
          <h3 className="text-xs font-bold text-white uppercase tracking-wider">
            Últimas noticias
          </h3>
        </div>
      </div>
      <div className="p-4">
        {noticias.length === 0 ? (
          <div className="text-center py-6 text-sm text-slate-500">
            No hay noticias recientes.
          </div>
        ) : (
          <div className="space-y-3">
            {noticias.map((n) => (
              <div key={n.id_noticia} className="text-sm">
                <h4 className="text-white font-semibold leading-snug">{n.titulo}</h4>
                {n.external_url && (
                  <a
                    href={n.external_url}
                    target="_blank"
                    rel="noopener noreferrer"
                    className="text-xs text-emerald-400 hover:underline mt-1 inline-block"
                  >
                    Leer más
                  </a>
                )}
              </div>
            ))}
          </div>
        )}
      </div>
    </div>
  );
}

type TeamStandingsAndNewsProps = {
  posicion: PosicionActual | null | undefined;
  noticias: NoticiaOverview[];
};

export default function TeamStandingsAndNews({
  posicion,
  noticias,
}: TeamStandingsAndNewsProps) {
  return (
    <div className="flex flex-col gap-4">
      <TeamStandings posicion={posicion} />
      <TeamNews noticias={noticias} />
    </div>
  );
}
