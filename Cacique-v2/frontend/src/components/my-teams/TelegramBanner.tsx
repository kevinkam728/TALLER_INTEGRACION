'use client';

import Link from 'next/link';
import { Send } from 'lucide-react';
import type { TelegramStatusDTO } from '@/lib/types';

type TelegramBannerProps = {
  telegramStatus: TelegramStatusDTO | null;
};

export default function TelegramBanner({
  telegramStatus,
}: TelegramBannerProps) {
  const vinculado = telegramStatus?.vinculado ?? false;

  return (
    <section className="bg-slate-900 border border-slate-800 rounded-xl p-4">
      <div className="flex flex-col md:flex-row md:items-start md:justify-between gap-4">
        {/* Izquierda: ícono + título + descripción + estado */}
        <div className="flex flex-col gap-2 md:flex-row md:items-center md:gap-4">
          <div className="flex items-center gap-3">
            <Send className="w-5 h-5 text-emerald-400 shrink-0" />
            <div>
              <h3 className="text-sm font-bold text-white">
                Notificaciones por Telegram
              </h3>
              <p className="text-xs text-slate-400 leading-relaxed">
                Recibe alertas en tiempo real: inicio de partido, goles y
                resultado final de tus equipos favoritos.
              </p>
              <p className={`text-xs font-medium mt-1 ${
                vinculado ? 'text-emerald-400' : 'text-slate-400'
              }`}>
                {vinculado
                  ? 'Cuenta vinculada'
                  : 'Vincula tu cuenta para recibir notificaciones de tus equipos favoritos.'}
              </p>
            </div>
          </div>
        </div>

        {/* Derecha: botón */}
        <div className="flex items-end gap-2 md:items-center">
          <Link
            href="/profile?tab=telegram"
            className="inline-flex items-center justify-center gap-2 whitespace-nowrap shrink-0 px-4 py-2 rounded-lg bg-emerald-500 hover:bg-emerald-400 text-slate-950 font-semibold transition-colors cursor-pointer"
          >
            {vinculado ? 'Gestionar Telegram' : 'Vincular Telegram'}
          </Link>
        </div>
      </div>
    </section>
  );
}
