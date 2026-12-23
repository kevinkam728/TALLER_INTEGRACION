'use client';

import Link from 'next/link';
import { Calendar, Trophy } from 'lucide-react';
import type { PartidoOverview } from '@/lib/types';

const fmtFecha = (iso: string | null | undefined): string => {
  if (!iso) return '';
  try {
    return new Intl.DateTimeFormat('es-AR', {
      timeZone: 'America/Argentina/Buenos_Aires',
      day: '2-digit',
      month: '2-digit',
      year: 'numeric',
    }).format(new Date(iso));
  } catch {
    return iso;
  }
};

const fmtHora = (iso: string | null | undefined): string => {
  if (!iso) return '';
  try {
    return new Intl.DateTimeFormat('es-AR', {
      timeZone: 'America/Argentina/Buenos_Aires',
      hour: '2-digit',
      minute: '2-digit',
    }).format(new Date(iso));
  } catch {
    return iso;
  }
};

type PartidoCardProps = {
  partido: PartidoOverview;
};

function PartidoCard({ partido }: PartidoCardProps) {
  const colorByResultado = {
    G: 'text-emerald-400',
    E: 'text-slate-400',
    P: 'text-rose-400',
  } as const;

  const resultadoColor =
    colorByResultado[partido.resultado ?? 'E'] ?? 'text-slate-400';

  return (
    <Link href={`/matches/${partido.id_partido}`} className="block">
      <div className="flex items-center gap-3 px-3 py-2.5 bg-slate-900/50 border border-slate-800 rounded-lg">
        {partido.rival_escudo_url ? (
          <img
            src={partido.rival_escudo_url}
            alt=""
            loading="lazy"
            className="w-7 h-7 rounded border border-slate-700 object-contain p-0.5"
          />
        ) : (
          <div className="w-7 h-7 rounded bg-slate-800 flex items-center justify-center text-[10px] text-slate-500">
            ⚽
          </div>
        )}
        <div className="flex flex-col min-w-0">
          <span
            className="text-slate-100 font-medium truncate"
            title={partido.rival_nombre ?? ''}
          >
            {partido.rival_nombre}
          </span>
          <span className="text-xs text-slate-400 truncate">
            {partido.competicion ?? ''}
          </span>
        </div>
        <div className="flex items-center gap-3 shrink-0 whitespace-nowrap text-right">
          <div className="flex flex-col">
            {partido.estado === 'finalizado' ? (
              <div className="flex items-baseline gap-1 text-sm font-mono tabular-nums">
                <span className={`font-bold ${resultadoColor}`}>
                  {partido.goles_equipo ?? ''}
                </span>
                <span className="text-slate-500">-</span>
                <span className={`font-bold ${resultadoColor}`}>
                  {partido.goles_rival ?? ''}
                </span>
              </div>
            ) : (
              <span className="text-slate-400">{fmtHora(partido.fecha_hora)}</span>
            )}
            <span className="text-[10px] text-slate-500 block mt-0.5">
              {fmtFecha(partido.fecha_hora)}
            </span>
          </div>
          <span className={`w-1 h-1 rounded-full bg-slate-500`}></span>
          <span className={`text-[10px] font-medium uppercase ${
            partido.estado === 'finalizado'
              ? 'text-slate-500'
              : 'text-emerald-500'
          }`}>
            {partido.estado === 'finalizado' ? 'FINALIZADO' : 'PRÓXIMO'}
          </span>
        </div>
      </div>
    </Link>
  );
}

type TeamMatchesCardsProps = {
  proximos_partidos: PartidoOverview[];
  ultimos_resultados: PartidoOverview[];
};

export default function TeamMatchesCards({
  proximos_partidos,
  ultimos_resultados,
}: TeamMatchesCardsProps) {
  return (
    <div className="flex flex-col gap-4">
      {/* Próximos partidos */}
      <div className="bg-slate-900 border border-slate-800 rounded-xl overflow-hidden">
        <div className="flex items-center gap-2 px-4 py-3 border-b border-slate-800">
          <Calendar className="w-4 h-4 text-slate-400" />
          <h3 className="text-xs font-bold text-white uppercase tracking-wider">
            Próximos partidos
          </h3>
        </div>
        <div className="p-3">
          {proximos_partidos.length === 0 ? (
            <div className="text-center py-6 text-sm text-slate-500">
              No hay partidos programados.
            </div>
          ) : (
            <div className="space-y-1">{proximos_partidos.map((p) => <PartidoCard key={p.id_partido} partido={p} />)}</div>
          )}
        </div>
      </div>

      {/* Últimos resultados */}
      <div className="bg-slate-900 border border-slate-800 rounded-xl overflow-hidden">
        <div className="flex items-center gap-2 px-4 py-3 border-b border-slate-800">
          <Trophy className="w-4 h-4 text-slate-400" />
          <h3 className="text-xs font-bold text-white uppercase tracking-wider">
            Últimos resultados
          </h3>
        </div>
        <div className="p-3">
          {ultimos_resultados.length === 0 ? (
            <div className="text-center py-6 text-sm text-slate-500">
              No hay resultados recientes.
            </div>
          ) : (
            <div className="space-y-1">{ultimos_resultados.map((p) => <PartidoCard key={p.id_partido} partido={p} />)}</div>
          )}
        </div>
      </div>
    </div>
  );
}
