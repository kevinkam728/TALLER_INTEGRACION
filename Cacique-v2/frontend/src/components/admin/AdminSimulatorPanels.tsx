'use client';

import { useState } from 'react';
import type { BackendSimulatorStatusResponse, MatchDetailResponse } from '@/lib/types';
import type {
  SimulatorEventType,
  SimulatorSide,
  StatsSaveState,
} from '@/components/admin/useAdminSimulator';
import type { EditableStatKey, RawStatsPair, StatsSide } from '@/lib/match-stats';
import { TabsProvider, TabsList, TabTrigger, TabContent } from '@/components/ui/tabs';
import { AdminSimulatorEventsPanel } from '@/components/admin/AdminSimulatorEventsPanel';
import { AdminSimulatorStatsPanel } from '@/components/admin/AdminSimulatorStatsPanel';
import { AdminSimulatorLineupsPanel } from '@/components/admin/AdminSimulatorLineupsPanel';
import { BarChart3, Flag, Users } from 'lucide-react';

interface Props {
  detail: MatchDetailResponse | null;
  status: BackendSimulatorStatusResponse | null;
  busy: string | null;
  rawStats: RawStatsPair | null;
  statsSaveState: StatsSaveState;
  statsError: string | null;
  onInject: (tipo: SimulatorEventType, origen: SimulatorSide) => void;
  onUpdateStat: (side: StatsSide, key: EditableStatKey, value: number) => void;
  onGenerateLineups: () => void;
}

export function AdminSimulatorPanels({
  detail,
  status,
  busy,
  rawStats,
  statsSaveState,
  statsError,
  onInject,
  onUpdateStat,
  onGenerateLineups,
}: Props) {
  const [tab, setTab] = useState('eventos');
  const finished = status?.state === 'stopped' || detail?.estado === 'finalizado';

  return (
    <TabsProvider value={tab} onValueChange={setTab}>
      <TabsList className="w-full">
        <TabTrigger value="eventos" className="flex-1">
          <Flag className="w-4 h-4" strokeWidth={1.5} aria-hidden="true" /> Eventos
        </TabTrigger>
        <TabTrigger value="estadisticas" className="flex-1">
          <BarChart3 className="w-4 h-4" strokeWidth={1.5} aria-hidden="true" /> Estadísticas
        </TabTrigger>
        <TabTrigger value="alineaciones" className="flex-1">
          <Users className="w-4 h-4" strokeWidth={1.5} aria-hidden="true" /> Alineaciones
        </TabTrigger>
      </TabsList>

      <TabContent value="eventos" className="mt-3">
        <AdminSimulatorEventsPanel
          detail={detail}
          status={status}
          busy={busy}
          finished={finished}
          onInject={onInject}
        />
      </TabContent>
      <TabContent value="estadisticas" className="mt-3">
        <AdminSimulatorStatsPanel
          stats={rawStats}
          onUpdateStat={onUpdateStat}
          saveState={statsSaveState}
          saveError={statsError}
        />
      </TabContent>
      <TabContent value="alineaciones" className="mt-3">
        <AdminSimulatorLineupsPanel
          detail={detail}
          status={status}
          loading={busy === 'lineups'}
          disabled={busy !== null}
          onGenerate={onGenerateLineups}
        />
      </TabContent>
    </TabsProvider>
  );
}
