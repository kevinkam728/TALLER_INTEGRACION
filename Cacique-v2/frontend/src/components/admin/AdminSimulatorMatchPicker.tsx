'use client';

import type { AdminSimulationSummary, MatchBasicResponse } from '@/lib/types';
import { Select } from '@/components/ui/select';
import { Button } from '@/components/ui/button';
import { getMatchStatusLabel, getTeamsFromJuega } from '@/lib/utils';
import { Play } from 'lucide-react';

interface Props {
  matches: MatchBasicResponse[];
  activeSims: AdminSimulationSummary[];
  selectedId: string;
  onSelect: (value: string) => void;
  autoPlay: boolean;
  onAutoPlayChange: (value: boolean) => void;
  intervalSeconds: number;
  onIntervalChange: (value: number) => void;
  onStart: () => void;
  loading: boolean;
}

export function AdminSimulatorMatchPicker({
  matches,
  activeSims,
  selectedId,
  onSelect,
  autoPlay,
  onAutoPlayChange,
  intervalSeconds,
  onIntervalChange,
  onStart,
  loading,
}: Props) {
  const knownIds = new Set(matches.map((m) => String(m.id_partido)));
  const options = [
    { value: 'new', label: 'Nuevo partido demo (Local FC vs Visitante United)' },
    ...matches.map((match) => {
      const { local, visitante } = getTeamsFromJuega(match.juega);
      const status = getMatchStatusLabel(match.estado).label;
      return {
        value: String(match.id_partido),
        label: `${local?.nombre || 'Local'} vs ${visitante?.nombre || 'Visitante'} · ${status} · #${match.id_partido}`,
      };
    }),
    ...activeSims
      .filter((sim) => !knownIds.has(String(sim.match_id)))
      .map((sim) => ({
        value: String(sim.match_id),
        label: `Simulación activa #${sim.match_id} · min ${sim.current_minute} · ${sim.state}`,
      })),
  ];

  return (
    <div className="space-y-4">
      <Select
        label="Partido demo compatible con simulación"
        value={selectedId}
        onChange={(e) => onSelect(e.target.value)}
        options={options}
        disabled={loading}
      />
      <p className="text-xs text-slate-400">
        Solo los partidos demo con <code className="text-slate-300">espn_id sim_*</code> son
        compatibles. El backend rechaza partidos reales de ESPN para no pisar datos reales.
      </p>
      <div className="flex flex-wrap items-end gap-4">
        <label className="flex items-center gap-2 text-sm text-slate-300 cursor-pointer select-none">
          <input
            type="checkbox"
            checked={autoPlay}
            onChange={(e) => onAutoPlayChange(e.target.checked)}
            disabled={loading}
            className="h-4 w-4 rounded border-slate-800 bg-slate-900 accent-emerald-500"
          />
          Auto-play
        </label>
        <label className="flex items-center gap-2 text-sm text-slate-300">
          <span>Intervalo (s)</span>
          <input
            type="number"
            min={0.5}
            max={60}
            step={0.5}
            value={intervalSeconds}
            onChange={(e) => onIntervalChange(Number(e.target.value) || 2)}
            disabled={loading || !autoPlay}
            className="w-20 rounded-md border border-slate-800 bg-slate-900 px-2 py-1.5 text-sm text-white focus:outline-none focus-visible:border-emerald-500 focus-visible:ring-1 focus-visible:ring-emerald-500/50 disabled:opacity-50"
          />
        </label>
        <Button onClick={onStart} isLoading={loading} className="gap-2">
          <Play className="w-4 h-4" strokeWidth={1.5} aria-hidden="true" /> Iniciar simulación
        </Button>
      </div>
    </div>
  );
}
