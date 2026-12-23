'use client';

import { Skeleton } from '@/components/ui/skeleton';
import { AdminFeedbackBanner } from '@/components/admin/AdminFeedbackBanner';
import { AdminSimulatorMatchPicker } from '@/components/admin/AdminSimulatorMatchPicker';
import { AdminSimulatorControls } from '@/components/admin/AdminSimulatorControls';
import { AdminSimulatorPanels } from '@/components/admin/AdminSimulatorPanels';
import { AdminSimulatorPreviewPane } from '@/components/admin/AdminSimulatorPreviewPane';
import { useAdminSimulator } from '@/components/admin/useAdminSimulator';
import { RefreshCw, ShieldAlert } from 'lucide-react';

export function AdminSimulatorTab() {
  const sim = useAdminSimulator();

  if (sim.loading) {
    return (
      <div className="space-y-4">
        <Skeleton className="h-16 w-full" />
        <Skeleton className="h-24 w-full" />
        <div className="grid grid-cols-1 xl:grid-cols-2 gap-6">
          <Skeleton className="h-64 w-full" />
          <Skeleton className="h-64 w-full" />
        </div>
      </div>
    );
  }

  if (sim.error) {
    return (
      <div className="bg-slate-950/65 backdrop-blur-md border border-white/[0.08] rounded-xl py-10 px-4 text-center space-y-3">
        <p className="text-sm text-red-400">{sim.error}</p>
        <button
          type="button"
          onClick={() => void sim.refreshLists(true)}
          className="inline-flex items-center gap-2 text-sm text-emerald-400 hover:text-emerald-300 transition-colors"
        >
          <RefreshCw className="w-4 h-4" strokeWidth={1.5} aria-hidden="true" /> Reintentar
        </button>
      </div>
    );
  }

  const focusedMatch =
    sim.detail ?? sim.demoMatches.find((m) => m.id_partido === sim.sessionId) ?? null;
  const hasFocusedMatch = sim.sessionId != null && focusedMatch != null;

  return (
    <div className="space-y-4">
      <div className="flex gap-2.5 border-l-2 border-amber-500 bg-slate-900/70 px-4 py-3 text-xs text-slate-300">
        <ShieldAlert
          className="w-4 h-4 flex-shrink-0 mt-0.5 text-amber-400"
          strokeWidth={1.5}
          aria-hidden="true"
        />
        <p>
          Los partidos simulados (<code className="text-white">espn_id sim_*</code>) nunca envían
          alertas a Telegram y quedan excluidos de la sincronización ESPN. Solo se pueden simular
          partidos demo compatibles; el backend rechaza partidos reales de ESPN.
        </p>
      </div>

      <div className="bg-slate-950/65 backdrop-blur-md border border-white/[0.08] rounded-xl px-5 py-4">
        <AdminSimulatorMatchPicker
          matches={sim.demoMatches}
          activeSims={sim.activeSims}
          selectedId={sim.selectedId}
          onSelect={sim.handleSelect}
          autoPlay={sim.autoPlay}
          onAutoPlayChange={sim.setAutoPlay}
          intervalSeconds={sim.intervalSeconds}
          onIntervalChange={sim.setIntervalSeconds}
          onStart={sim.handleStart}
          loading={sim.busy === 'start'}
        />
      </div>

      {sim.actionMessage && (
        <AdminFeedbackBanner type={sim.actionMessage.type}>
          {sim.actionMessage.text}
        </AdminFeedbackBanner>
      )}

      <div className="grid grid-cols-1 xl:grid-cols-2 gap-6 items-start">
        <div className="min-w-0 xl:sticky xl:top-20">
          <AdminSimulatorPreviewPane match={focusedMatch} detail={sim.detail} />
        </div>

        <div className="min-w-0 space-y-3">
          {hasFocusedMatch ? (
            <>
              <AdminSimulatorControls
                status={sim.status}
                detail={sim.detail}
                busy={sim.busy}
                onTick={sim.handleTick}
                onHalftime={sim.handleHalftime}
                onFinish={sim.handleFinish}
                onPause={sim.handlePause}
                onResume={sim.handleResume}
                onReset={() => void sim.handleReset()}
              />
              <AdminSimulatorPanels
                detail={sim.detail}
                status={sim.status}
                busy={sim.busy}
                rawStats={sim.rawStats}
                statsSaveState={sim.statsSaveState}
                statsError={sim.statsError}
                onInject={sim.handleInject}
                onUpdateStat={sim.updateStat}
                onGenerateLineups={() => void sim.handleGenerateLineups()}
              />
            </>
          ) : (
            <div className="bg-slate-950/65 backdrop-blur-md border border-white/[0.08] rounded-xl py-8 px-4 text-center text-sm text-slate-400">
              Elegí un partido demo existente o creá uno nuevo y presioná{' '}
              <span className="text-white">Iniciar simulación</span>.
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
