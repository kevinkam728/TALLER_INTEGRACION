'use client';

import type { AdminUserItem } from '@/lib/types';
import { AdminUserRow } from '@/components/admin/AdminUserRow';

interface Props {
  users: AdminUserItem[];
  currentUserId: number | undefined;
  disabled: boolean;
  onToggleRole: (user: AdminUserItem) => void;
  onToggleActive: (user: AdminUserItem) => void;
  onDelete: (user: AdminUserItem) => void;
}

export function AdminUsersTable({
  users,
  currentUserId,
  disabled,
  onToggleRole,
  onToggleActive,
  onDelete,
}: Props) {
  return (
    <div className="overflow-x-auto">
      <table className="w-full min-w-[860px] text-sm">
        <thead>
          <tr className="text-left text-[11px] uppercase tracking-[0.16em] text-slate-400">
            <th className="pb-2 pr-4 font-medium">Usuario</th>
            <th className="pb-2 pr-4 font-medium">Rol</th>
            <th className="pb-2 pr-4 font-medium">Estado</th>
            <th className="pb-2 pr-4 font-medium">Telegram</th>
            <th className="pb-2 text-right font-medium">Acciones</th>
          </tr>
        </thead>
        <tbody>
          {users.map((item) => (
            <AdminUserRow
              key={item.id_usuario}
              user={item}
              isSelf={currentUserId === item.id_usuario}
              disabled={disabled}
              onToggleRole={onToggleRole}
              onToggleActive={onToggleActive}
              onDelete={onDelete}
            />
          ))}
        </tbody>
      </table>
    </div>
  );
}
