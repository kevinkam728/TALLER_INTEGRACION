'use client';

import type { AdminBackupFileInfo } from '@/lib/types';
import { Button } from '@/components/ui/button';
import { formatDateTime } from '@/lib/utils';
import { formatBytes } from '@/components/admin/admin-utils';
import { Database, Download, Trash2 } from 'lucide-react';

interface Props {
  backups: AdminBackupFileInfo[];
  downloading: string | null;
  disabled: boolean;
  onDownload: (backup: AdminBackupFileInfo) => void;
  onDelete: (backup: AdminBackupFileInfo) => void;
}

export function AdminBackupsTable({
  backups,
  downloading,
  disabled,
  onDownload,
  onDelete,
}: Props) {
  return (
    <div className="overflow-x-auto">
      <table className="w-full min-w-[640px] text-sm">
        <thead>
          <tr className="text-left text-[11px] uppercase tracking-[0.16em] text-slate-400">
            <th className="pb-2 pr-4 font-medium">Nombre</th>
            <th className="pb-2 pr-4 font-medium">Fecha</th>
            <th className="pb-2 pr-4 font-medium">Tamaño</th>
            <th className="pb-2 text-right font-medium">Acciones</th>
          </tr>
        </thead>
        <tbody>
          {backups.map((backup) => (
            <tr key={backup.nombre} className="border-t border-slate-800">
              <td className="py-3 pr-4 max-w-[320px]">
                <div className="flex items-center gap-2 min-w-0">
                  <Database
                    className="w-4 h-4 text-slate-400 flex-shrink-0"
                    strokeWidth={1.5}
                    aria-hidden="true"
                  />
                  <span
                    className="font-mono text-xs text-white truncate block"
                    title={backup.nombre}
                  >
                    {backup.nombre}
                  </span>
                </div>
              </td>
              <td className="py-3 pr-4 text-slate-300 whitespace-nowrap">
                {formatDateTime(backup.fecha)}
              </td>
              <td className="py-3 pr-4 text-slate-300 whitespace-nowrap tabular-nums">
                {formatBytes(backup.tamano_bytes)}
              </td>
              <td className="py-3">
                <div className="flex items-center justify-end gap-2">
                  <Button
                    size="sm"
                    variant="outline"
                    isLoading={downloading === backup.nombre}
                    disabled={disabled && downloading !== backup.nombre}
                    onClick={() => onDownload(backup)}
                  >
                    <Download className="w-3.5 h-3.5" strokeWidth={1.5} aria-hidden="true" />
                    Descargar
                  </Button>
                  <Button
                    size="sm"
                    variant="ghost"
                    disabled={disabled}
                    onClick={() => onDelete(backup)}
                    className="text-red-400 hover:text-red-400 hover:bg-red-500/10"
                  >
                    <Trash2 className="w-3.5 h-3.5" strokeWidth={1.5} aria-hidden="true" />
                    Eliminar
                  </Button>
                </div>
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
