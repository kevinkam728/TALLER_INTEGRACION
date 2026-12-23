'use client';

import { Card, CardContent } from '@/components/ui/card';
import { BarChart3 } from 'lucide-react';
import { cn } from '@/lib/utils';

type EquipoResumen = {
  id_equipo: number;
  tipo: 'local' | 'visitante';
  equipo: {
    nombre: string;
    escudo_url: string | null;
  };
};

type Stat = {
  nombre: string;
  seccion?: string | null;
  valor_local?: number | string | null;
  valor_visitante?: number | string | null;
  formato?: string | null;
  valor_local_display?: string | null;
  valor_visitante_display?: string | null;
  destacar_local?: boolean;
  destacar_visita?: boolean;
};

export function MatchStatsTab({
  estadisticas,
  equipos = [],
}: {
  estadisticas: Stat[];
  equipos?: EquipoResumen[];
}) {
  const stats = estadisticas ?? [];

  if (stats.length === 0) {
    return (
      <Card className="glass">
        <CardContent className="p-12 text-center">
          <BarChart3 className="w-10 h-10 text-slate-600 mx-auto mb-3" />
          <p className="text-slate-400">
            No hay estadísticas disponibles aún
            <br />
            <span className="text-xs text-slate-500">
              Las estadísticas comparativas aparecerán tras el enriquecimiento del partido.
            </span>
          </p>
        </CardContent>
      </Card>
    );
  }

  const tieneDato = (s: Stat) => s.valor_local != null || s.valor_visitante != null;

  // Resolver equipos local/visitante para la cabecera
  const equipoLocal = equipos.find((e) => e.tipo === 'local')?.equipo;
  const equipoVisitante = equipos.find((e) => e.tipo === 'visitante')?.equipo;

  // Agrupar estadísticas por sección, mostrando solo secciones con al menos una métrica
  const seccionesMap = new Map<string, Stat[]>();
  for (const stat of stats) {
    const clave = stat.seccion || 'Otras';
    const lista = seccionesMap.get(clave) ?? [];
    lista.push(stat);
    seccionesMap.set(clave, lista);
  }

  const toNum = (v: number | string | null | undefined) => (v == null ? 0 : Number(v));

  // Porcentajes de la barra dual (suman 100). Para porcentajes (posesion/precision) usa el
  // valor directamente; para numeros, proporcional al total de la fila.
  const porcentajesBarra = (vLocal: number, vVisita: number) => {
    const total = vLocal + vVisita;
    if (total <= 0) return { local: 0, visita: 0 };
    return { local: (vLocal / total) * 100, visita: (vVisita / total) * 100 };
  };

  return (
    <Card className="overflow-hidden">
      <CardContent className="p-0">
        {/* Cabecera compacta: escudo + nombre | Estadísticas del partido | nombre + escudo */}
        <div className="bg-slate-900/50 px-6 py-4 border-b border-slate-800/50">
          <div className="max-w-3xl mx-auto flex flex-col md:flex-row md:items-center justify-between gap-4">
            <div className="flex items-center gap-3">
              {equipoLocal?.escudo_url ? (
                <img src={equipoLocal.escudo_url} alt="" className="w-8 h-8 rounded" />
              ) : (
                <div className="w-8 h-8 rounded bg-slate-800" />
              )}
              <span className="text-sm font-medium text-white">{equipoLocal?.nombre ?? 'Local'}</span>
            </div>
            <span className="text-xs font-semibold text-slate-400 uppercase tracking-wider">
              Estadísticas del partido
            </span>
            <div className="flex items-center gap-3">
              <span className="text-sm font-medium text-white text-right">{equipoVisitante?.nombre ?? 'Visitante'}</span>
              {equipoVisitante?.escudo_url ? (
                <img src={equipoVisitante.escudo_url} alt="" className="w-8 h-8 rounded" />
              ) : (
                <div className="w-8 h-8 rounded bg-slate-800" />
              )}
            </div>
          </div>
        </div>

        <div className="divide-y divide-slate-800/50">
          {[...seccionesMap.entries()].map(([seccion, items]) => {
            const itemsConDato = items.filter(tieneDato);
            if (itemsConDato.length === 0) return null;
            return (
              <div key={seccion} className="px-6 py-4">
                <h3 className="mb-3 text-[10px] font-bold text-slate-500 uppercase tracking-wider">
                  {seccion}
                </h3>
                <div className="space-y-3">
                  {items.map((stat) => {
                    const vLocal = toNum(stat.valor_local);
                    const vVisita = toNum(stat.valor_visitante);
                    const esPorcentaje = stat.formato === 'porcentaje';
                    const { local: localPct, visita: visitaPct } = porcentajesBarra(vLocal, vVisita);
                    const ambosCero = vLocal === 0 && vVisita === 0;

                    const valorLocalMostrar =
                      stat.valor_local_display ??
                      (esPorcentaje
                        ? `${vLocal}%`
                        : stat.valor_local == null
                          ? '—'
                          : String(vLocal));
                    const valorVisitaMostrar =
                      stat.valor_visitante_display ??
                      (esPorcentaje
                        ? `${vVisita}%`
                        : stat.valor_visitante == null
                          ? '—'
                          : String(vVisita));

                  const colorLocal = stat.destacar_local ? 'text-emerald-400' : 'text-slate-300';
                  const colorVisita = stat.destacar_visita ? 'text-cyan-400' : 'text-slate-300';
                  const pesoLocal = stat.destacar_local ? 'font-bold' : 'font-normal';
                  const pesoVisita = stat.destacar_visita ? 'font-bold' : 'font-normal';

                  return (
                    <div
                      key={`${seccion}-${stat.nombre}`}
                      className="flex items-center gap-4"
                    >
                      {/* Valor local */}
                      <div className="w-20 text-right text-xs tabular-nums">
                        <span className={cn('block', pesoLocal, colorLocal)}>{valorLocalMostrar}</span>
                      </div>

                      {/* Nombre de métrica centrado + barra dual */}
                      <div className="flex-1 flex flex-col items-center gap-1">
                        <span className="text-xs text-slate-400">{stat.nombre}</span>
                        <div className="w-full h-3.5 rounded-full overflow-hidden bg-slate-800/50 flex">
                          {!ambosCero && (
                            <>
                              <div
                                className="h-full bg-emerald-500 transition-all duration-300"
                                style={{ width: `${Math.round(localPct)}%` }}
                              />
                              <div
                                className="h-full bg-cyan-500 transition-all duration-300"
                                style={{ width: `${Math.round(visitaPct)}%` }}
                              />
                            </>
                          )}
                        </div>
                      </div>

                      {/* Valor visitante */}
                      <div className="w-20 text-left text-xs tabular-nums">
                        <span className={cn('block', pesoVisita, colorVisita)}>{valorVisitaMostrar}</span>
                      </div>
                    </div>
                  );
                })}
              </div>
            </div>
            );
          })}
        </div>
      </CardContent>
    </Card>
  );
}
