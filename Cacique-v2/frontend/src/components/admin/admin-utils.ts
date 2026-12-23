import type { AdminUserItem } from '@/lib/types';

export type AdminSection =
  | 'resumen'
  | 'simulador'
  | 'moderacion'
  | 'backups'
  | 'usuarios'
  | 'sistema';

export function formatBytes(bytes: number): string {
  if (!Number.isFinite(bytes) || bytes < 0) return '—';
  if (bytes < 1024) return `${bytes} B`;
  const units = ['KB', 'MB', 'GB', 'TB'];
  let value = bytes / 1024;
  let unit = 0;
  while (value >= 1024 && unit < units.length - 1) {
    value /= 1024;
    unit += 1;
  }
  return `${value.toFixed(value >= 10 ? 1 : 2)} ${units[unit]}`;
}

export function getErrorMessage(error: unknown, fallback: string): string {
  if (error instanceof Error && error.message) return error.message;
  return fallback;
}

function humanizeFlagKey(key: string): string {
  const spaced = key.replace(/_/g, ' ').trim();
  return spaced.charAt(0).toUpperCase() + spaced.slice(1);
}

function humanizeToken(key: string, rawValue: string): string {
  const value = rawValue.trim();
  const isTrue = /^(true|1|sí|si)$/i.test(value);
  const isFalse = /^(false|0|no)$/i.test(value);
  const numeric = Number(value);

  switch (key) {
    case 'habilitado':
      return isTrue ? 'Habilitado' : isFalse ? 'Deshabilitado' : value;
    case 'token_presente':
      return isTrue ? 'Token presente' : isFalse ? 'Token ausente' : value;
    case 'usuarios_vinculados':
      if (Number.isFinite(numeric)) {
        return `${numeric} ${numeric === 1 ? 'usuario vinculado' : 'usuarios vinculados'}`;
      }
      return value;
    case 'running':
      return isTrue ? 'En ejecución' : isFalse ? 'Detenido' : value;
    case 'jobs':
      if (Number.isFinite(numeric)) {
        return `${numeric} ${numeric === 1 ? 'tarea programada' : 'tareas programadas'}`;
      }
      return value;
    case 'llm_configurado':
      return isTrue ? 'LLM configurado' : isFalse ? 'LLM no configurado' : value;
    default:
      return `${humanizeFlagKey(key)}: ${isTrue ? 'Sí' : isFalse ? 'No' : value}`;
  }
}

/**
 * Presenta en lenguaje legible los detalles técnicos `clave=valor` que
 * devuelve el backend (solo para render; no altera la respuesta de la API).
 */
export function humanizeAdminDetail(detail: string | null | undefined): string {
  if (!detail) return 'Sin detalle reportado';
  if (!detail.includes('=')) return detail;

  const parts = detail
    .split(/[;,]/)
    .map((part) => part.trim())
    .filter(Boolean);

  return parts
    .map((part) => {
      const separator = part.indexOf('=');
      if (separator === -1) return part;
      const key = part.slice(0, separator).trim().toLowerCase();
      const value = part.slice(separator + 1).trim();
      return humanizeToken(key, value);
    })
    .join(' · ');
}

export function triggerBlobDownload(blob: Blob, filename: string): void {
  const url = URL.createObjectURL(blob);
  const anchor = document.createElement('a');
  anchor.href = url;
  anchor.download = filename;
  document.body.appendChild(anchor);
  anchor.click();
  anchor.remove();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}

export type AdminUserPendingAction =
  | { kind: 'role'; user: AdminUserItem; nextEsAdmin: boolean }
  | { kind: 'active'; user: AdminUserItem; nextActivo: boolean }
  | { kind: 'delete'; user: AdminUserItem };

export function describeAdminUserAction(pending: AdminUserPendingAction) {
  const name = `${pending.user.nombre_usuario} (${pending.user.correo})`;
  if (pending.kind === 'role') {
    return {
      title: pending.nextEsAdmin ? 'Otorgar rol de administrador' : 'Quitar rol de administrador',
      description: pending.nextEsAdmin
        ? `¿Confirmás que ${name} pase a ser administrador? Tendrá acceso a este panel.`
        : `¿Confirmás que ${name} deje de ser administrador?`,
      confirmLabel: pending.nextEsAdmin ? 'Otorgar admin' : 'Quitar admin',
      destructive: !pending.nextEsAdmin,
    };
  }
  if (pending.kind === 'active') {
    return {
      title: pending.nextActivo ? 'Desbloquear usuario' : 'Bloquear usuario',
      description: pending.nextActivo
        ? `¿Confirmás que ${name} pueda volver a iniciar sesión?`
        : `¿Confirmás que ${name} quede bloqueado y no pueda iniciar sesión?`,
      confirmLabel: pending.nextActivo ? 'Desbloquear' : 'Bloquear',
      destructive: !pending.nextActivo,
    };
  }
  return {
    title: 'Eliminar usuario',
    description: `¿Confirmás que querés eliminar la cuenta de ${name}? Esta acción es irreversible.`,
    confirmLabel: 'Eliminar usuario',
    destructive: true,
  };
}
