'use client';

import type { MatchDetailResponse } from '@/lib/types';
import {
  normalizeTimelineEvents,
  type CanonicalEventType,
  type NormalizedTimelineEvent,
} from '@/lib/match-events';
import { cn } from '@/lib/utils';
import { Card, CardContent } from '@/components/ui/card';
import { ArrowLeftRight, Circle, CircleX, Clock, Flag, Tv } from 'lucide-react';

function GoalBallIcon({ className }: { className?: string }) {
  return (
    <svg
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth="1.8"
      strokeLinecap="round"
      strokeLinejoin="round"
      className={className}
      aria-hidden="true"
    >
      <circle cx="12" cy="12" r="9" />
      <path d="M12 7.2 15.6 9.8 14.2 14h-4.4L8.4 9.8 12 7.2Z" />
      <path d="M12 3v4.2M20.2 9.2l-4.6.6M17 19l-2.8-5M7 19l2.8-5M3.8 9.2l4.6.6" />
    </svg>
  );
}

function EventIcon({ type }: { type: CanonicalEventType }) {
  let icon = <Circle className="h-3 w-3 text-slate-500" strokeWidth={1.8} aria-hidden="true" />;

  switch (type) {
    case 'gol':
    case 'penal':
      icon = <GoalBallIcon className="h-4 w-4 text-emerald-400" />;
      break;
    case 'en_contra':
      icon = <GoalBallIcon className="h-4 w-4 text-red-400" />;
      break;
    case 'tarjeta_amarilla':
      icon = <span className="inline-block h-3.5 w-2.5 rounded-[2px] bg-amber-400" aria-hidden="true" />;
      break;
    case 'tarjeta_roja':
      icon = <span className="inline-block h-3.5 w-2.5 rounded-[2px] bg-red-500" aria-hidden="true" />;
      break;
    case 'doble_amarilla':
      icon = (
        <span className="relative inline-block h-3.5 w-3.5" aria-hidden="true">
          <span className="absolute left-0 top-0 h-3.5 w-2.5 -rotate-6 rounded-[2px] bg-amber-400" />
          <span className="absolute bottom-0 right-0 h-3.5 w-2.5 rotate-6 rounded-[2px] bg-red-500" />
        </span>
      );
      break;
    case 'cambio':
      icon = <ArrowLeftRight className="h-3.5 w-3.5 text-sky-400" strokeWidth={1.9} aria-hidden="true" />;
      break;
    case 'var':
      icon = <Tv className="h-3.5 w-3.5 text-slate-300" strokeWidth={1.8} aria-hidden="true" />;
      break;
    case 'penal_fallado':
      icon = <CircleX className="h-4 w-4 text-red-400" strokeWidth={1.8} aria-hidden="true" />;
      break;
    case 'inicio':
    case 'final':
      icon = <Flag className="h-3.5 w-3.5 text-slate-400" strokeWidth={1.8} aria-hidden="true" />;
      break;
    case 'entretiempo':
      icon = <Clock className="h-3.5 w-3.5 text-slate-400" strokeWidth={1.8} aria-hidden="true" />;
      break;
    default:
      break;
  }

  return <span className="flex h-4 w-4 shrink-0 items-center justify-center">{icon}</span>;
}

function MinuteBadge({ label }: { label: string }) {
  return (
    <span className="relative z-10 w-11 shrink-0 rounded-full border border-slate-700/70 bg-slate-900 py-0.5 text-center text-xs font-semibold tabular-nums text-slate-300">
      {label}
    </span>
  );
}

function EventTextBlock({
  event,
  align = 'left',
}: {
  event: NormalizedTimelineEvent;
  align?: 'left' | 'right';
}) {
  return (
    <span
      className={cn(
        'min-w-0 flex-1 truncate text-sm',
        align === 'right' ? 'text-right' : 'text-left'
      )}
      title={event.fullText}
    >
      <span className="font-medium text-slate-100">{event.title}</span>
      {event.detail && (
        <>
          <span className="mx-1.5 text-slate-600">·</span>
          <span className="text-xs text-slate-400">{event.detail}</span>
        </>
      )}
    </span>
  );
}

function MobileEventRow({ event }: { event: NormalizedTimelineEvent }) {
  return (
    <div
      className="relative grid grid-cols-[auto_auto_1fr] items-center gap-2.5 rounded-lg px-2 py-2 transition-colors hover:bg-white/[0.03] md:hidden"
      title={event.fullText}
    >
      <MinuteBadge label={event.minuteLabel} />
      <EventIcon type={event.type} />
      <div className="flex min-w-0 items-center gap-2">
        <EventTextBlock event={event} />
        {event.side !== 'neutral' && event.teamShort && (
          <span
            className="shrink-0 rounded bg-slate-800/70 px-1.5 py-0.5 text-[10px] font-semibold uppercase tracking-wide text-slate-400"
            title={event.teamName}
          >
            {event.teamShort}
          </span>
        )}
      </div>
    </div>
  );
}

function DesktopTeamRow({ event }: { event: NormalizedTimelineEvent }) {
  return (
    <div
      className="relative hidden grid-cols-[1fr_auto_1fr] items-center gap-3 rounded-lg px-2 py-2 transition-colors hover:bg-white/[0.03] md:grid"
      title={event.fullText}
    >
      {event.side === 'local' ? (
        <div className="flex min-w-0 items-center justify-end gap-2">
          <EventTextBlock event={event} align="right" />
          <EventIcon type={event.type} />
        </div>
      ) : (
        <div aria-hidden="true" />
      )}

      <MinuteBadge label={event.minuteLabel} />

      {event.side === 'visitante' ? (
        <div className="flex min-w-0 items-center justify-start gap-2">
          <EventIcon type={event.type} />
          <EventTextBlock event={event} align="left" />
        </div>
      ) : (
        <div aria-hidden="true" />
      )}
    </div>
  );
}

function DesktopNeutralRow({ event }: { event: NormalizedTimelineEvent }) {
  return (
    <div
      className="relative hidden items-center gap-3 rounded-lg px-2 py-2 transition-colors hover:bg-white/[0.03] md:flex"
      title={event.fullText}
    >
      <span className="h-px flex-1 bg-slate-800/80" aria-hidden="true" />
      <div className="relative z-10 flex shrink-0 items-center gap-2 rounded-full border border-slate-800/70 bg-slate-950/80 px-3 py-0.5 backdrop-blur-md">
        <span className="text-xs font-semibold tabular-nums text-slate-300">{event.minuteLabel}</span>
        <span className="text-slate-600">·</span>
        <EventIcon type={event.type} />
        <span className="text-xs font-medium text-slate-300">{event.title}</span>
      </div>
      <span className="h-px flex-1 bg-slate-800/80" aria-hidden="true" />
    </div>
  );
}

export function MatchTimelineTab({ match }: { match: MatchDetailResponse }) {
  const eventos = normalizeTimelineEvents(match.eventos, match.juega);

  if (eventos.length === 0) {
    return (
      <Card variant="glass">
        <CardContent className="p-12 text-center">
          <Clock className="mx-auto mb-3 h-10 w-10 text-slate-600" />
          <p className="text-slate-400">
            No hay eventos registrados aún
            <br />
            <span className="text-xs text-slate-500">
              El minuto a minuto aparecerá una vez comience el partido.
            </span>
          </p>
        </CardContent>
      </Card>
    );
  }

  return (
    <Card variant="glass" className="overflow-hidden">
      <CardContent className="p-0">
        <div className="relative px-1 py-3 md:px-4 md:py-4">
          {/* Eje central sutil detrás de la columna del minuto (solo desktop) */}
          <div
            className="pointer-events-none absolute inset-y-3 left-1/2 hidden w-px -translate-x-1/2 bg-slate-800/80 md:block"
            aria-hidden="true"
          />

          <div className="relative flex flex-col">
            {eventos.map((event) =>
              event.side === 'neutral' ? (
                <div key={event.key}>
                  <DesktopNeutralRow event={event} />
                  <MobileEventRow event={event} />
                </div>
              ) : (
                <div key={event.key}>
                  <DesktopTeamRow event={event} />
                  <MobileEventRow event={event} />
                </div>
              )
            )}
          </div>
        </div>
      </CardContent>
    </Card>
  );
}
