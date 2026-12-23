'use client';

import type { MatchDetailResponse } from '@/lib/types';
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card';
import { User, Flag } from 'lucide-react';

type Side = 'local' | 'visitante';

export function MatchLineupsTab({ match }: { match: MatchDetailResponse }) {
  const teams = (match.juega ?? []).reduce(
    (acc, j) => {
      if (j.tipo === 'local') acc.local = j.equipo;
      if (j.tipo === 'visitante') acc.visitante = j.equipo;
      return acc;
    },
    { local: undefined as { nombre?: string } | undefined, visitante: undefined as { nombre?: string } | undefined }
  );
  const { local, visitante } = teams;
  const alineaciones = match.alineaciones ?? {};

  const renderSide = (side: Side) => {
    const al = alineaciones[side];
    const nombre = side === 'local' ? local?.nombre : visitante?.nombre;
    const titulares = al?.titulares ?? [];
    const suplentes = al?.suplentes ?? [];
    const tieneJugadores = titulares.length > 0 || suplentes.length > 0;
    const tieneEsquema = Boolean(al?.esquema);
    if (!al || (!tieneJugadores && !tieneEsquema)) {
      return (
        <Card className="glass h-full flex flex-col">
          <CardContent className="p-6 text-center flex-1">
            <User className="w-8 h-8 text-slate-600 mx-auto mb-2" />
            <p className="text-xs text-slate-400">Alineación aún no disponible</p>
          </CardContent>
        </Card>
      );
    }
    return (
      <Card className="glass h-full overflow-hidden">
        <CardHeader className="pb-3">
          <CardTitle className="text-sm font-semibold text-white flex items-center gap-2">
            <Flag className="w-3 h-3" />
            {nombre || (side === 'local' ? 'Local' : 'Visitante')}
            {al.esquema && <span className="text-xs text-slate-500 ml-2">· {al.esquema}</span>}
          </CardTitle>
        </CardHeader>
        <CardContent className="p-0">
          {!tieneJugadores ? (
            <div className="px-4 py-8 text-center">
              {al.esquema && (
                <p className="text-sm font-semibold text-slate-200 mb-1">
                  Formación {al.esquema}
                </p>
              )}
              <p className="text-xs text-slate-500">Nómina de jugadores no publicada por ESPN</p>
            </div>
          ) : (
            <>
              <div className="px-4 py-3 border-b border-slate-800/50">
                <span className="text-[10px] uppercase tracking-wider text-slate-400 font-semibold">Titulares</span>
              </div>
              <div className="divide-y divide-slate-800/40">
                {titulares.map((p, i) => (
                  <div key={`t-${side}-${i}`} className="px-4 py-2.5 flex items-center gap-3 text-sm">
                    <span className="w-5 text-center text-slate-400 font-mono">{p.dorsal || i + 1}</span>
                    <span className="font-medium text-white truncate">{p.nombre}</span>
                    <span className="text-xs text-slate-500 px-2 py-0.5 bg-slate-800 rounded">{p.posicion || '—'}</span>
                    {p.evento && <span className="ml-auto text-slate-400 text-[10px]">{p.evento}</span>}
                  </div>
                ))}
                {titulares.length === 0 && (
                  <div className="px-4 py-6 text-center text-slate-500 text-xs">Sin titulares registrados</div>
                )}
              </div>
              {suplentes.length > 0 && (
                <>
                  <div className="px-4 py-3 border-b border-slate-800/50">
                    <span className="text-[10px] uppercase tracking-wider text-slate-400 font-semibold">Suplentes</span>
                  </div>
                  <div className="divide-y divide-slate-800/40">
                    {suplentes.map((p, i) => (
                      <div key={`s-${side}-${i}`} className="px-4 py-2.5 flex items-center gap-3 text-sm text-slate-400">
                        <span className="w-5 text-center font-mono">{p.dorsal || '—'}</span>
                        <span className="truncate">{p.nombre}</span>
                        <span className="text-xs px-2 py-0.5 bg-slate-800 rounded">{p.posicion || '—'}</span>
                      </div>
                    ))}
                  </div>
                </>
              )}
            </>
          )}
        </CardContent>
      </Card>
    );
  };

  const hayDatos = Object.values(alineaciones).some(
    (a) => Boolean(a.esquema) || a.titulares.length > 0 || a.suplentes.length > 0
  );
  if (!hayDatos) {
    return (
      <Card className="glass">
        <CardContent className="p-12 text-center">
          <User className="w-10 h-10 text-slate-600 mx-auto mb-3" />
          <p className="text-slate-400">Alineaciones aún no disponibles</p>
          <p className="text-xs text-slate-500 mt-1">
            Se publicarán cuando el partido esté cerca de iniciar o en vivo.
          </p>
        </CardContent>
      </Card>
    );
  }

  return (
    <div className="grid gap-4 md:grid-cols-2">
      {renderSide('local')}
      {renderSide('visitante')}
    </div>
  );
}
