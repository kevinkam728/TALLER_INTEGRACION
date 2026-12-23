'use client';

import { useCallback, useEffect, useRef, useState } from 'react';
import { api } from '@/lib/api';
import { useAuth } from '@/lib/auth-context';
import type { AdminUserListResponse } from '@/lib/types';
import {
  describeAdminUserAction,
  getErrorMessage,
  type AdminUserPendingAction,
} from '@/components/admin/admin-utils';
import { AdminFeedbackBanner } from '@/components/admin/AdminFeedbackBanner';
import { AdminUsersFilters } from '@/components/admin/AdminUsersFilters';
import { AdminUsersPanel, USERS_PAGE_SIZE } from '@/components/admin/AdminUsersPanel';
import { AdminConfirmModal } from '@/components/admin/AdminConfirmModal';

export function AdminUsersTab() {
  const { user: currentUser } = useAuth();
  const [searchInput, setSearchInput] = useState('');
  const [query, setQuery] = useState('');
  const [rol, setRol] = useState('');
  const [activo, setActivo] = useState('');
  const [offset, setOffset] = useState(0);
  const [data, setData] = useState<AdminUserListResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [pending, setPending] = useState<AdminUserPendingAction | null>(null);
  const [submitting, setSubmitting] = useState(false);
  const [feedback, setFeedback] = useState<{ type: 'ok' | 'error'; text: string } | null>(null);
  const requestSeq = useRef(0);

  useEffect(() => {
    const timer = setTimeout(() => {
      setQuery(searchInput.trim());
      setOffset(0);
    }, 350);
    return () => clearTimeout(timer);
  }, [searchInput]);

  const load = useCallback(
    async (silent = false) => {
      const seq = ++requestSeq.current;
      if (!silent) setLoading(true);
      try {
        const result = await api.getAdminUsers({
          q: query || undefined,
          rol: rol || undefined,
          activo: activo === '' ? undefined : activo === 'true',
          limit: USERS_PAGE_SIZE,
          offset,
        });
        if (seq !== requestSeq.current) return;
        setData(result);
        setError(null);
      } catch (err) {
        if (seq !== requestSeq.current) return;
        const message = getErrorMessage(err, 'No se pudieron cargar los usuarios');
        if (silent) setFeedback({ type: 'error', text: message });
        else setError(message);
      } finally {
        if (seq === requestSeq.current) setLoading(false);
      }
    },
    [query, rol, activo, offset]
  );

  useEffect(() => {
    void Promise.resolve().then(() => load());
  }, [load]);

  const setFilter = (setter: (value: string) => void, value: string) => {
    setter(value);
    setOffset(0);
    setFeedback(null);
  };

  const hasFilters = searchInput !== '' || rol !== '' || activo !== '';
  const clearFilters = () => {
    setSearchInput('');
    setQuery('');
    setRol('');
    setActivo('');
    setOffset(0);
    setFeedback(null);
  };

  const requestAction = (action: AdminUserPendingAction) => {
    setFeedback(null);
    setPending(action);
  };

  const handleConfirm = async () => {
    if (!pending || submitting) return;
    const action = pending;
    setSubmitting(true);
    try {
      if (action.kind === 'role') {
        const res = await api.updateAdminUser(action.user.id_usuario, {
          es_admin: action.nextEsAdmin,
        });
        setFeedback({ type: 'ok', text: `${res.mensaje}: ${action.user.nombre_usuario}` });
      } else if (action.kind === 'active') {
        const res = await api.updateAdminUser(action.user.id_usuario, {
          activo: action.nextActivo,
        });
        setFeedback({ type: 'ok', text: `${res.mensaje}: ${action.user.nombre_usuario}` });
      } else {
        const res = await api.deleteAdminUser(action.user.id_usuario);
        setFeedback({ type: 'ok', text: `${res.mensaje}: ${action.user.nombre_usuario}` });
      }
      setPending(null);
      if (action.kind === 'delete' && data?.usuarios.length === 1 && offset > 0) {
        setOffset(Math.max(0, offset - USERS_PAGE_SIZE));
      } else {
        await load(true);
      }
    } catch (err) {
      setPending(null);
      setFeedback({
        type: 'error',
        text: getErrorMessage(err, 'No se pudo completar la acción'),
      });
    } finally {
      setSubmitting(false);
    }
  };

  const modalCopy = pending ? describeAdminUserAction(pending) : null;

  return (
    <div className="space-y-4">
      <AdminUsersFilters
        search={searchInput}
        onSearchChange={(value) => {
          setSearchInput(value);
          setFeedback(null);
        }}
        rol={rol}
        onRolChange={(value) => setFilter(setRol, value)}
        activo={activo}
        onActivoChange={(value) => setFilter(setActivo, value)}
        total={data?.total ?? 0}
        loading={loading}
        onRefresh={() => void load()}
      />

      {feedback && <AdminFeedbackBanner type={feedback.type}>{feedback.text}</AdminFeedbackBanner>}

      <AdminUsersPanel
        loading={loading}
        error={error}
        data={data}
        hasFilters={hasFilters}
        currentUserId={currentUser?.id_usuario}
        submitting={submitting}
        offset={offset}
        onOffsetChange={setOffset}
        onRetry={() => void load()}
        onClearFilters={clearFilters}
        onToggleRole={(u) => requestAction({ kind: 'role', user: u, nextEsAdmin: !u.es_admin })}
        onToggleActive={(u) => requestAction({ kind: 'active', user: u, nextActivo: !u.activo })}
        onDelete={(u) => requestAction({ kind: 'delete', user: u })}
      />

      <AdminConfirmModal
        open={pending !== null}
        title={modalCopy?.title ?? ''}
        description={modalCopy?.description ?? ''}
        confirmLabel={modalCopy?.confirmLabel ?? 'Confirmar'}
        loading={submitting}
        destructive={modalCopy?.destructive ?? true}
        onConfirm={() => void handleConfirm()}
        onCancel={() => {
          if (!submitting) setPending(null);
        }}
      />
    </div>
  );
}
