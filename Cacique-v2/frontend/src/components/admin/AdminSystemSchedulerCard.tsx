'use client';

import type { AdminSubsystemStatus } from '@/lib/types';
import { cn, formatDateTime } from '@/lib/utils';
import { humanizeAdminDetail } from '@/components/admin/admin-utils';
import { Database } from 'lucide-react';

interface Props {
  subsystem: AdminSubsystemStatus | undefined;
}

export function AdminSystemSchedulerCard({ subsystem }: Props) {
  const jobs = subsystem?.jobs ?? [];
  const disponible = Boolean(subsystem?.disponible);
  const detail = humanizeAdminDetail(subsystem?.detalle);

  return (
    <div className="min-w-0 bg-slate-950/65 backdrop-blur-md border border-white/[0.08] rounded-xl">
      <div className="flex items-start justify-between gap-3 px-5 py-4 border-b border-slate-800">
        <div className="min-w-0">
          <p className="text-[11px] uppercase tracking-[0.16em] text-slate-400">
            Workers APScheduler
          </p>
          <p className="text-xs text-slate-400 truncate mt-1" title={detail}>
            {detail}
          </p>
        </div>
        <span
          className={cn(
            'flex-shrink-0 inline-flex items-center gap-1.5 text-[11px] font-medium uppercase tracking-[0.1em]',
            disponible ? 'text-emerald-400' : 'text-slate-400'
          )}
        >
          <span
            className={cn(
              'h-1.5 w-1.5 rounded-full',
              disponible ? 'bg-emerald-400' : 'bg-slate-500'
            )}
            aria-hidden="true"
          />
          {disponible ? 'Activo' : 'Inactivo'}
        </span>
      </div>
      <div className="px-5 py-4">
        {jobs.length > 0 ? (
          <div className="overflow-x-auto">
            <table className="w-full min-w-[520px] text-sm">
              <thead>
                <tr className="text-left text-[11px] uppercase tracking-[0.16em] text-slate-400">
                  <th className="pb-2 pr-4 font-medium">Job ID</th>
                  <th className="pb-2 pr-4 font-medium">Intervalo</th>
                  <th className="pb-2 font-medium">Próxima ejecución</th>
                </tr>
              </thead>
              <tbody>
                {jobs.map((job) => (
                  <tr key={job.id} className="border-t border-slate-800">
                    <td className="py-2.5 pr-4 font-mono text-xs text-white break-all">
                      {job.id}
                    </td>
                    <td className="py-2.5 pr-4 font-mono text-xs text-slate-400 break-all">
                      {job.trigger}
                    </td>
                    <td className="py-2.5 text-xs text-slate-300 whitespace-nowrap">
                      {job.next_run_time ? (
                        <span title={job.next_run_time}>{formatDateTime(job.next_run_time)}</span>
                      ) : (
                        '—'
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        ) : (
          <div className="py-4 text-center">
            <Database
              className="mx-auto h-5 w-5 text-slate-400"
              strokeWidth={1.5}
              aria-hidden="true"
            />
            <p className="text-xs text-slate-400 mt-2">
              Sin jobs registrados en el scheduler.
            </p>
          </div>
        )}
      </div>
    </div>
  );
}
