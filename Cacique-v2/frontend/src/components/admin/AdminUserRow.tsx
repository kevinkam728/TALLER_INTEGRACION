'use client';

import type { AdminUserItem } from '@/lib/types';
import { Avatar } from '@/components/ui/avatar';
import { Button } from '@/components/ui/button';
import { cn } from '@/lib/utils';
import { Send, Shield, ShieldOff, Trash2, UserCheck, UserX } from 'lucide-react';

interface Props {
  user: AdminUserItem;
  isSelf: boolean;
  disabled: boolean;
  onToggleRole: (user: AdminUserItem) => void;
  onToggleActive: (user: AdminUserItem) => void;
  onDelete: (user: AdminUserItem) => void;
}

export function AdminUserRow({
  user,
  isSelf,
  disabled,
  onToggleRole,
  onToggleActive,
  onDelete,
}: Props) {
  const demoteBlocked = isSelf && user.es_admin;
  const blockBlocked = isSelf && user.activo;
  const deleteBlocked = isSelf;

  return (
    <tr className="border-t border-slate-800 align-middle">
      <td className="py-3 pr-4 max-w-[300px]">
        <div className="flex items-center gap-3 min-w-0">
          <Avatar fallback={user.nombre_usuario} size="sm" />
          <div className="min-w-0">
            <p className="text-sm font-medium text-white truncate">
              {user.nombre_usuario}
              {isSelf && <span className="ml-1.5 text-[11px] font-normal text-emerald-400">(vos)</span>}
            </p>
            <p className="text-xs text-slate-400 truncate" title={user.correo}>
              {user.correo}
            </p>
          </div>
        </div>
      </td>
      <td className="py-3 pr-4 whitespace-nowrap">
        <span
          className={cn(
            'text-[11px] font-medium uppercase tracking-[0.1em]',
            user.es_admin ? 'text-emerald-400' : 'text-slate-400'
          )}
        >
          {user.es_admin ? 'Admin' : 'Usuario'}
        </span>
      </td>
      <td className="py-3 pr-4 whitespace-nowrap">
        <span
          className={cn(
            'inline-flex items-center gap-1.5 text-[11px] font-medium uppercase tracking-[0.1em]',
            user.activo ? 'text-emerald-400' : 'text-red-400'
          )}
        >
          <span
            className={cn(
              'h-1.5 w-1.5 rounded-full',
              user.activo ? 'bg-emerald-400' : 'bg-red-500'
            )}
            aria-hidden="true"
          />
          {user.activo ? 'Activo' : 'Bloqueado'}
        </span>
      </td>
      <td className="py-3 pr-4 whitespace-nowrap">
        <span
          className={cn(
            'inline-flex items-center gap-1.5 text-xs',
            user.telegram_vinculado ? 'text-white' : 'text-slate-400'
          )}
        >
          {user.telegram_vinculado && (
            <Send
              className="w-3 h-3 text-emerald-400"
              strokeWidth={1.5}
              aria-hidden="true"
            />
          )}
          {user.telegram_vinculado ? 'Vinculado' : 'Sin Telegram'}
        </span>
      </td>
      <td className="py-3">
        <div className="flex flex-wrap items-center justify-end gap-1.5">
          <Button
            size="sm"
            variant="outline"
            className="px-2 py-1 text-xs"
            disabled={disabled || demoteBlocked}
            onClick={() => onToggleRole(user)}
            title={
              demoteBlocked
                ? 'No podés quitarte tu propio rol de administrador'
                : user.es_admin
                  ? `Quitar rol admin a ${user.nombre_usuario}`
                  : `Dar rol admin a ${user.nombre_usuario}`
            }
          >
            {user.es_admin ? (
              <ShieldOff className="w-3.5 h-3.5" strokeWidth={1.5} aria-hidden="true" />
            ) : (
              <Shield className="w-3.5 h-3.5" strokeWidth={1.5} aria-hidden="true" />
            )}
            {user.es_admin ? 'Quitar admin' : 'Hacer admin'}
          </Button>
          <Button
            size="sm"
            variant="outline"
            className={
              user.activo
                ? 'px-2 py-1 text-xs text-red-400 border-red-500/40 hover:bg-red-500/10'
                : 'px-2 py-1 text-xs text-emerald-400 border-emerald-500/40 hover:bg-emerald-400/10'
            }
            disabled={disabled || blockBlocked}
            onClick={() => onToggleActive(user)}
            title={
              blockBlocked
                ? 'No podés bloquear tu propia cuenta'
                : user.activo
                  ? `Bloquear a ${user.nombre_usuario}`
                  : `Desbloquear a ${user.nombre_usuario}`
            }
          >
            {user.activo ? (
              <UserX className="w-3.5 h-3.5" strokeWidth={1.5} aria-hidden="true" />
            ) : (
              <UserCheck className="w-3.5 h-3.5" strokeWidth={1.5} aria-hidden="true" />
            )}
            {user.activo ? 'Bloquear' : 'Desbloquear'}
          </Button>
          <Button
            size="sm"
            variant="ghost"
            className="px-2 py-1 text-xs text-red-400 hover:text-red-400 hover:bg-red-500/10"
            disabled={disabled || deleteBlocked}
            onClick={() => onDelete(user)}
            title={
              deleteBlocked
                ? 'No podés eliminar tu propia cuenta'
                : `Eliminar la cuenta de ${user.nombre_usuario}`
            }
          >
            <Trash2 className="w-3.5 h-3.5" strokeWidth={1.5} aria-hidden="true" />
            Eliminar
          </Button>
        </div>
      </td>
    </tr>
  );
}
