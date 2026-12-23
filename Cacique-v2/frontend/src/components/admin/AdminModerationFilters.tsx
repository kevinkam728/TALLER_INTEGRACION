'use client';

import { Select } from '@/components/ui/select';
import { Button } from '@/components/ui/button';
import { RefreshCw } from 'lucide-react';

const STATUS_OPTIONS = [
  { value: '', label: 'Todos' },
  { value: 'pendiente', label: 'Pendiente' },
  { value: 'en_revision', label: 'En revisión' },
  { value: 'resuelto', label: 'Resuelto' },
  { value: 'rechazado', label: 'Rechazado' },
];

const TYPE_OPTIONS = [
  { value: '', label: 'Todos los tipos' },
  { value: 'fallo', label: 'Fallo' },
  { value: 'error', label: 'Error técnico' },
  { value: 'mejora', label: 'Mejora' },
  { value: 'sugerencia', label: 'Sugerencia' },
  { value: 'contenido', label: 'Contenido' },
  { value: 'otro', label: 'Otro' },
];

const COUNT_KEYS: Record<string, string> = {
  pendiente: 'pendiente',
  en_revision: 'en_revision',
  resuelto: 'resuelto',
  rechazado: 'rechazado',
};

interface Props {
  estado: string;
  tipo: string;
  counts: Record<string, number>;
  total: number;
  loading: boolean;
  onEstadoChange: (value: string) => void;
  onTipoChange: (value: string) => void;
  onRefresh: () => void;
}

export function AdminModerationFilters({
  estado,
  tipo,
  counts,
  total,
  loading,
  onEstadoChange,
  onTipoChange,
  onRefresh,
}: Props) {
  const statusOptions = STATUS_OPTIONS.map((option) => {
    const key = COUNT_KEYS[option.value];
    const count = key ? counts[key] : undefined;
    return option.value && count !== undefined
      ? { ...option, label: `${option.label} (${count})` }
      : option;
  });

  return (
    <div className="flex flex-col gap-3 border-b border-slate-800 pb-4 lg:flex-row lg:items-end">
      <div className="w-full lg:w-56">
        <Select
          label="Estado"
          id="admin-moderation-status"
          value={estado}
          onChange={(e) => onEstadoChange(e.target.value)}
          options={statusOptions}
          disabled={loading}
        />
      </div>
      <div className="w-full lg:w-56">
        <Select
          label="Tipo"
          id="admin-moderation-type"
          value={tipo}
          onChange={(e) => onTipoChange(e.target.value)}
          options={TYPE_OPTIONS}
          disabled={loading}
        />
      </div>
      <div className="flex flex-1 items-center justify-between gap-3 lg:justify-end">
        <span className="text-xs text-slate-400 tabular-nums whitespace-nowrap">
          {total === 1 ? '1 reporte' : `${total.toLocaleString('es-AR')} reportes`}
        </span>
        <Button variant="outline" size="sm" onClick={onRefresh} disabled={loading}>
          <RefreshCw
            className={loading ? 'w-4 h-4 animate-spin' : 'w-4 h-4'}
            strokeWidth={1.5}
            aria-hidden="true"
          />
          Actualizar
        </Button>
      </div>
    </div>
  );
}
