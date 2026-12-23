'use client';

import type { MatchDetailResponse, JuegaResponse } from '@/lib/types';
import { Card, CardContent } from '@/components/ui/card';
import { Trophy, ShieldCheck, Users } from 'lucide-react';
import { cn } from '@/lib/utils';

const resultadoColor: Record<string, string> = {
  G: 'text-emerald-400',
  E: 'text-slate-400',
  P: 'text-rose-400',
};

type EquipoResumen = NonNullable<JuegaResponse['equipo']>;

function EquipoBadge({
  equipo,
  label,
  valor,
}: {
  equipo: EquipoResumen | null | undefined;
  label: string;
  valor: string;
}) {
  return (
    <div className="text-center">
      <div className="flex items-center justify-center gap-2 mb-1">
        {equipo?.escudo_url ? (
          <img src={equipo.escudo_url} alt="" className="w-6 h-6 rounded" />
        ) : (
          <div className="w-6 h-6 rounded bg-slate-800" />
        )}
        <span className="text-[11px] font-semibold text-slate-300">{equipo?.nombre ?? '—'}</span>
      </div>
      <div className="text-[10px] text-slate-500 uppercase">{label}</div>
      <div className="text-2xl font-bold tabular-nums text-white">{valor}</div>
    </div>
  );
}

const rachaLetras = (racha: string | null | undefined) =>
  (racha || '').split('-').map((l, idx) => (
    <span key={`${l}-${idx}`} className={`font-bold text-xs inline-flex h-6 w-6 items-center justify-center rounded-md border ${resultadoColor[l] || 'text-slate-400'} border-slate-700/50`}>
      {l}
    </span>
  ));

export function MatchContextTab({ match }: { match: MatchDetailResponse }) {
  const ctx = match.contexto;
  const h2h = ctx?.h2h ?? [];

  const equipos: EquipoResumen[] = (match.juega ?? []).map((j) => j.equipo);
  const equipoLocal = equipos.find((e) => {
    const juega = (match.juega ?? []).find((jj) => jj.equipo.id_equipo === e.id_equipo);
    return juega?.tipo === 'local';
  });
  const equipoVisitante = equipos.find((e) => {
    const juega = (match.juega ?? []).find((jj) => jj.equipo.id_equipo === e.id_equipo);
    return juega?.tipo === 'visitante';
  });

  if (!ctx && h2h.length === 0) {
    return (
      <Card className="glass">
        <CardContent className="p-12 text-center">
          <Users className="w-10 h-10 text-slate-600 mx-auto mb-3" />
          <p className="text-slate-400">Sin contexto de liga disponible aún</p>
        </CardContent>
      </Card>
    );
  }

  return (
    <div className="grid gap-4">
      {/* Posición y racha lado a lado */}
      <div className="grid gap-4 md:grid-cols-2">
        <Card className="glass overflow-hidden">
          <CardContent className="p-4">
            <div className="flex items-center gap-2 mb-3">
              <Trophy className="w-4 h-4 text-slate-400" />
              <h3 className="text-sm font-semibold text-white">Posición en la tabla</h3>
            </div>
            <div className="grid grid-cols-2 gap-4">
              <EquipoBadge
                equipo={equipoLocal}
                label="Local"
                valor={ctx?.posicion_local != null ? `#${ctx.posicion_local}` : '—'}
              />
              <EquipoBadge
                equipo={equipoVisitante}
                label="Visitante"
                valor={ctx?.posicion_visitante != null ? `#${ctx.posicion_visitante}` : '—'}
              />
            </div>
          </CardContent>
        </Card>
        <Card className="glass overflow-hidden">
          <CardContent className="p-4">
            <div className="flex items-center gap-2 mb-3">
              <ShieldCheck className="w-4 h-4 text-slate-400" />
              <h3 className="text-sm font-semibold text-white">Racha últimos 5</h3>
            </div>
            <div className="grid grid-cols-2 gap-4">
              <div className="text-center">
                <div className="flex items-center justify-center gap-2 mb-2">
                  {equipoLocal?.escudo_url ? (
                    <img src={equipoLocal.escudo_url} alt="" className="w-5 h-5 rounded" />
                  ) : (
                    <div className="w-5 h-5 rounded bg-slate-800" />
                  )}
                  <span className="text-[11px] font-semibold text-slate-300">{equipoLocal?.nombre ?? 'Local'}</span>
                </div>
                <div className="flex justify-center gap-1">{rachaLetras(ctx?.racha_local)}</div>
              </div>
              <div className="text-center">
                <div className="flex items-center justify-center gap-2 mb-2">
                  {equipoVisitante?.escudo_url ? (
                    <img src={equipoVisitante.escudo_url} alt="" className="w-5 h-5 rounded" />
                  ) : (
                    <div className="w-5 h-5 rounded bg-slate-800" />
                  )}
                  <span className="text-[11px] font-semibold text-slate-300">
                    {equipoVisitante?.nombre ?? 'Visitante'}
                  </span>
                </div>
                <div className="flex justify-center gap-1">{rachaLetras(ctx?.racha_visitante)}</div>
              </div>
            </div>
          </CardContent>
        </Card>
      </div>

      {/* H2H */}
      <Card className="glass overflow-hidden">
        <CardContent className="p-4">
          <div className="flex items-center gap-2 mb-3">
            <Users className="w-4 h-4 text-slate-400" />
            <h3 className="text-sm font-semibold text-white">Enfrentamientos previos (H2H)</h3>
          </div>
          {h2h.length === 0 ? (
            <p className="text-sm text-slate-400 text-center py-4">
              Sin enfrentamientos previos registrados entre estos equipos.
            </p>
          ) : (
            <div className="divide-y divide-slate-800/50">
              {h2h.map((h, idx) => {
                const fecha = h.fecha_hora ? new Date(h.fecha_hora).toLocaleDateString('es-AR', {
                  day: '2-digit',
                  month: '2-digit',
                  year: 'numeric',
                }) : '';
                const localNom = h.equipo_local ?? 'Local';
                const visitaNom = h.equipo_visitante ?? 'Visitante';
                return (
                  <div
                    key={h.id_partido ?? h.espn_id ?? `idx-${idx}`}
                    className="px-4 py-3 flex items-center justify-between text-sm"
                  >
                    <div className="flex flex-col">
                      <span className="text-slate-300">{fecha}</span>
                      <span className="text-xs text-slate-500">
                        {localNom} {h.resultado_local ?? '—'} - {h.resultado_visitante ?? '—'} {visitaNom}
                      </span>
                    </div>
                    <div className="text-right">
                      <span
                        className={cn(
                          'font-bold tabular-nums text-white',
                          h.resultado_local != null && h.resultado_visitante != null &&
                          h.resultado_local > h.resultado_visitante ? 'text-emerald-400' : 'text-slate-400'
                        )}
                      >
                        {h.resultado_local ?? '—'}
                      </span>
                      <span className="text-slate-500">-</span>
                      <span
                        className={cn(
                          'font-bold tabular-nums text-white',
                          h.resultado_local != null && h.resultado_visitante != null &&
                          h.resultado_visitante > h.resultado_local ? 'text-emerald-400' : 'text-slate-400'
                        )}
                      >
                        {h.resultado_visitante ?? '—'}
                      </span>
                      <span className="text-[10px] text-slate-500 ml-1">({h.estado})</span>
                    </div>
                  </div>
                );
              })}
            </div>
          )}
        </CardContent>
      </Card>
    </div>
  );
}
