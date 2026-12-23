'use client';

import type { AdminUserItem, AdminUserListResponse } from '@/lib/types';
import { Skeleton } from '@/components/ui/skeleton';
import { Button } from '@/components/ui/button';
import { AdminUsersTable } from '@/components/admin/AdminUsersTable';
import { AdminPagination } from '@/components/admin/AdminPagination';
import { RefreshCw, Users } from 'lucide-react';

export const USERS_PAGE_SIZE = 15;

interface Props {
  loading: boolean;
  error: string | null;
  data: AdminUserListResponse | null;
  hasFilters: boolean;
  currentUserId: number | undefined;
  submitting: boolean;
  offset: number;
  onOffsetChange: (offset: number) => void;
  onRetry: () => void;
  onClearFilters: () => void;
  onToggleRole: (user: AdminUserItem) => void;
  onToggleActive: (user: AdminUserItem) => void;
  onDelete: (user: AdminUserItem) => void;
}

export function AdminUsersPanel({
  loading,
  error,
  data,
  hasFilters,
  currentUserId,
  submitting,
  offset,
  onOffsetChange,
  onRetry,
  onClearFilters,
  onToggleRole,
  onToggleActive,
  onDelete,
}: Props) {
  return (
    <div className="min-w-0 bg-slate-950/65 backdrop-blur-md border border-white/[0.08] rounded-xl">
      <div className="px-4 py-4 space-y-4">
        {loading ? (
          <div className="space-y-3">
            {[0, 1, 2, 3, 4].map((i) => (
              <Skeleton key={i} className="h-12 w-full" />
            ))}
          </div>
        ) : error ? (
          <div className="py-10 text-center space-y-3">
            <p className="text-sm text-red-400">{error}</p>
            <button
              type="button"
              onClick={onRetry}
              className="inline-flex items-center gap-2 text-sm text-emerald-400 hover:text-emerald-300 transition-colors"
            >
              <RefreshCw className="w-4 h-4" strokeWidth={1.5} aria-hidden="true" /> Reintentar
            </button>
          </div>
        ) : data && data.usuarios.length > 0 ? (
          <>
            <AdminUsersTable
              users={data.usuarios}
              currentUserId={currentUserId}
              disabled={submitting}
              onToggleRole={onToggleRole}
              onToggleActive={onToggleActive}
              onDelete={onDelete}
            />
            <AdminPagination
              total={data.total}
              limit={USERS_PAGE_SIZE}
              offset={offset}
              onOffsetChange={onOffsetChange}
              disabled={loading || submitting}
            />
          </>
        ) : (
          <div className="py-12 text-center">
            <Users
              className="mx-auto w-6 h-6 text-slate-400"
              strokeWidth={1.5}
              aria-hidden="true"
            />
            <div className="mt-3">
              <p className="text-sm font-medium text-white">No se encontraron usuarios</p>
              <p className="text-xs text-slate-400 mt-1">
                {hasFilters
                  ? 'Probá ajustando la búsqueda o los filtros.'
                  : 'Todavía no hay cuentas registradas.'}
              </p>
            </div>
            {hasFilters && (
              <Button variant="outline" size="sm" onClick={onClearFilters} className="mt-4">
                Limpiar filtros
              </Button>
            )}
          </div>
        )}
      </div>
    </div>
  );
}
