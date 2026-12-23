'use client';

import { Input } from '@/components/ui/input';
import { Select } from '@/components/ui/select';
import { Button } from '@/components/ui/button';
import { RefreshCw, Search } from 'lucide-react';

const ROLE_OPTIONS = [
  { value: '', label: 'Todos los roles' },
  { value: 'admin', label: 'Administradores' },
  { value: 'user', label: 'Usuarios' },
];

const ACTIVE_OPTIONS = [
  { value: '', label: 'Todos los estados' },
  { value: 'true', label: 'Activos' },
  { value: 'false', label: 'Bloqueados' },
];

interface Props {
  search: string;
  onSearchChange: (value: string) => void;
  rol: string;
  onRolChange: (value: string) => void;
  activo: string;
  onActivoChange: (value: string) => void;
  total: number;
  loading: boolean;
  onRefresh: () => void;
}

export function AdminUsersFilters({
  search,
  onSearchChange,
  rol,
  onRolChange,
  activo,
  onActivoChange,
  total,
  loading,
  onRefresh,
}: Props) {
  return (
    <div className="border-b border-slate-800 pb-4">
      <div className="grid gap-3 lg:grid-cols-[minmax(0,1fr)_180px_180px_auto] lg:items-end">
        <div className="relative">
          <Input
            label="Buscar"
            id="admin-users-search"
            value={search}
            onChange={(e) => onSearchChange(e.target.value)}
            placeholder="Nombre de usuario o correo..."
            className="pl-9"
            disabled={loading}
          />
          <Search
            className="w-4 h-4 text-slate-400 absolute left-3 bottom-[13px] pointer-events-none"
            strokeWidth={1.5}
            aria-hidden="true"
          />
        </div>
        <Select
          label="Rol"
          id="admin-users-role"
          value={rol}
          onChange={(e) => onRolChange(e.target.value)}
          options={ROLE_OPTIONS}
          disabled={loading}
        />
        <Select
          label="Estado"
          id="admin-users-status"
          value={activo}
          onChange={(e) => onActivoChange(e.target.value)}
          options={ACTIVE_OPTIONS}
          disabled={loading}
        />
        <div className="flex items-center gap-3 lg:justify-end">
          <span className="text-xs text-slate-400 tabular-nums whitespace-nowrap">
            {total.toLocaleString('es-AR')} usuarios
          </span>
          <Button
            variant="outline"
            onClick={onRefresh}
            disabled={loading}
            className="h-[42px]"
          >
            <RefreshCw
              className={loading ? 'w-4 h-4 animate-spin' : 'w-4 h-4'}
              strokeWidth={1.5}
              aria-hidden="true"
            />
            Actualizar
          </Button>
        </div>
      </div>
    </div>
  );
}
