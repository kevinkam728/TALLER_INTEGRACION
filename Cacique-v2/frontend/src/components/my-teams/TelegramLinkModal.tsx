'use client';

import { createPortal } from 'react-dom';
import { useEffect, useRef, useState } from 'react';
import { api } from '@/lib/api';

type TelegramLinkModalProps = {
  open: boolean;
  onClose: () => void;
  teamId: number;
  currentChatId: string | null | undefined;
  botConfigurado: boolean;
  vinculado: boolean;
  onSaved?: () => void;
};

export default function TelegramLinkModal({
  open,
  onClose,
  teamId,
  currentChatId,
  botConfigurado,
  vinculado,
  onSaved,
}: TelegramLinkModalProps) {
  const [chatId, setChatId] = useState(currentChatId ?? '');
  const [saving, setSaving] = useState(false);
  const [msg, setMsg] = useState<{ kind: 'ok' | 'err'; text: string } | null>(null);
  const modalRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    setChatId(currentChatId ?? '');
    setMsg(null);
  }, [open, currentChatId]);

  const handleSave = async (e: React.FormEvent) => {
    e.preventDefault();
    setSaving(true);
    setMsg(null);
    try {
      const trimmed = chatId.trim() === '' ? null : chatId.trim();
      await api.updateChatIdTelegram(teamId, { chat_id_telegram: trimmed });
      setMsg({ kind: 'ok', text: trimmed ? 'Chat vinculado.' : 'Chat desvinculado.' });
      if (trimmed === null) setChatId('');
      onSaved?.();
    } catch {
      setMsg({ kind: 'err', text: 'No se pudo guardar. Intenta de nuevo.' });
    } finally {
      setSaving(false);
    }
  };

  if (!open) return null;

  return createPortal(
    <div
      ref={modalRef}
      className="fixed inset-0 z-[60] flex items-center justify-center bg-black/60 backdrop-blur-sm p-4"
      onClick={(e) => {
        if (e.target === modalRef.current) onClose();
      }}
    >
      <div
        className="bg-slate-900 border border-emerald-500/30 rounded-xl shadow-2xl w-full max-w-md p-6 ring-1 ring-white/5"
        onClick={(e) => e.stopPropagation()}
      >
        <h3 className="text-emerald-400 font-semibold text-lg mb-4 flex items-center gap-2">
          🔗 Telegram — {vinculado ? 'Vinculado' : 'Vincular chat'}
        </h3>

        <p className="text-slate-400 text-sm mb-4 leading-relaxed">
          Ingresa el <b>ID de chat</b> de tu conversación con el bot de Cacique.
          Para obtenerlo, escribe cualquier mensaje al bot y usa @userinfobot (o envía
          /start al bot de Cacique si lo expone).
        </p>

        <form onSubmit={handleSave} className="space-y-3 mb-4">
          <label className="block text-xs text-slate-500 uppercase tracking-wider">
            ID de chat de Telegram
          </label>
          <input
            className="w-full bg-slate-950 border border-slate-700 rounded-lg px-3 py-2 text-sm text-white focus:outline-none focus:border-emerald-400 transition-colors"
            placeholder="Ej: 123456789"
            value={chatId}
            onChange={(e) => setChatId(e.target.value)}
            disabled={saving}
          />
          <button
            type="submit"
            disabled={!botConfigurado || saving}
            className={`w-full py-2 rounded-lg text-sm font-medium transition-colors disabled:opacity-50 ${
              !botConfigurado
                ? 'bg-slate-800 text-slate-500 border border-slate-700'
                : 'bg-emerald-600 text-white hover:bg-emerald-500'
            }`}
          >
            {saving ? 'Guardando…' : vinculado ? 'Actualizar' : 'Vincular'}
          </button>
          {!botConfigurado && (
            <p className="text-xs text-amber-400/80 mt-1">
              El bot de Telegram no está configurado en el servidor. Los avisos no
              se enviarán hasta que se active.
            </p>
          )}
        </form>

        <button
          type="button"
          onClick={() => {
            setChatId('');
            void handleSave({ preventDefault: () => {} } as unknown as React.FormEvent);
          }}
          className="text-xs text-slate-500 hover:text-slate-300 underline mb-2"
        >
          {vinculado ? 'Desvincular chat' : 'Omitir por ahora'}
        </button>

        {msg && (
          <p
            className={`text-xs mt-2 rounded px-2 py-1.5 ${
              msg.kind === 'ok' ? 'bg-emerald-900/30 text-emerald-300 border border-emerald-500/40' : 'bg-rose-900/30 text-rose-300 border border-rose-500/40'
            }`}
          >
            {msg.text}
          </p>
        )}
      </div>
    </div>,
    document.body
  );
}
