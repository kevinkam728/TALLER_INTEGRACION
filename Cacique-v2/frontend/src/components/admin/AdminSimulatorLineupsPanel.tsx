'use client';

import type { BackendSimulatorStatusResponse, MatchDetailResponse } from '@/lib/types';
import { Button } from '@/components/ui/button';
import { getTeamsFromJuega } from '@/lib/utils';
import { Dices, Users } from 'lucide-react';

interface Props {
  detail: MatchDetailResponse | null;
  status: BackendSimulatorStatusResponse | null;
  loading: boolean;
  disabled: boolean;
  onGenerate: () => void;
}

export function AdminSimulatorLineupsPanel({ detail, status, loading, disabled, onGenerate }: Props) {
  const { local, visitante } = getTeamsFromJuega(detail?.juega);
  const alineaciones = detail?.alineaciones ?? status?.alineaciones ?? {};
  const sides = [
    { key: 'local' as const, name: local?.nombre || 'Local', color: 'text-emerald-400' },
    { key: 'visitante' as const, name: visitante?.nombre || 'Visitante', color: 'text-slate-300' },
  ];

  return (
    <div className="bg-slate-950/65 backdrop-blur-md border border-white/[0.08] rounded-xl">
      <div className="px-5 py-4 space-y-3">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div className="flex items-center gap-2 text-xs text-slate-400">
            <Users className="w-4 h-4 text-slate-400" strokeWidth={1.5} aria-hidden="true" />
            <span>Alineaciones persistidas del partido demo</span>
          </div>
          <Button
            size="sm"
            variant="outline"
            onClick={onGenerate}
            isLoading={loading}
            disabled={disabled || loading}
            className="gap-1.5"
          >
            {!loading && <Dices className="w-3.5 h-3.5" strokeWidth={1.5} aria-hidden="true" />}
            Generar / Regenerar alineaciones random
          </Button>
        </div>

        <div className="grid gap-3 sm:grid-cols-2">
          {sides.map(({ key, name, color }) => {
            const al = alineaciones[key];
            const titulares = al?.titulares?.length ?? 0;
            const suplentes = al?.suplentes?.length ?? 0;
            const total = titulares + suplentes;
            const esquema = al?.esquema || '—';
            return (
              <div
                key={key}
                className="rounded-md border border-slate-800 p-3 space-y-1"
              >
                <p className={`text-xs font-semibold truncate ${color}`} title={name}>
                  {name}
                </p>
                <p className="text-xs text-slate-400">
                  Formación:{' '}
                  <span className="font-mono font-semibold text-white">{esquema}</span>
                </p>
                <p className="text-xs text-slate-400">
                  Titulares: <span className="text-white">{titulares}</span> · Suplentes:{' '}
                  <span className="text-white">{suplentes}</span>
                </p>
                <p className="text-[11px] text-slate-400">Jugadores cargados: {total}</p>
              </div>
            );
          })}
        </div>
        <p className="text-[11px] text-slate-400">
          Las alineaciones usan formaciones 4-3-3, 4-4-2 o 4-2-3-1 y se sincronizan con la vista
          previa y la página pública del partido.
        </p>
      </div>
    </div>
  );
}
