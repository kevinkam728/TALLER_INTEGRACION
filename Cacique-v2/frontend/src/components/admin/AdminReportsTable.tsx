'use client';

import type { AdminReporte } from '@/lib/types';
import { AdminReportRow } from '@/components/admin/AdminReportRow';

interface Props {
  reportes: AdminReporte[];
  disabled: boolean;
  onReportSaved: () => void;
  onReportFeedback: (type: 'ok' | 'error', text: string) => void;
}

export function AdminReportsTable({
  reportes,
  disabled,
  onReportSaved,
  onReportFeedback,
}: Props) {
  return (
    <div className="overflow-x-auto bg-slate-950/65 backdrop-blur-md border border-white/[0.08] rounded-xl">
      <table className="w-full min-w-[860px] text-sm">
        <thead>
          <tr className="text-left text-[11px] uppercase tracking-[0.16em] text-slate-400">
            <th className="px-4 py-3 font-medium">Reporte</th>
            <th className="px-4 py-3 font-medium">Tipo</th>
            <th className="px-4 py-3 font-medium">Estado</th>
            <th className="px-4 py-3 text-right font-medium">Acciones</th>
          </tr>
        </thead>
        <tbody>
          {reportes.map((reporte) => (
            <AdminReportRow
              key={reporte.id_reporte}
              reporte={reporte}
              disabled={disabled}
              onSaved={onReportSaved}
              onFeedback={onReportFeedback}
            />
          ))}
        </tbody>
      </table>
    </div>
  );
}
