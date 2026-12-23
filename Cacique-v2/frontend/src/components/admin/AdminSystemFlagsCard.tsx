'use client';

import { cn } from '@/lib/utils';

const FLAG_ORDER = [
  'enable_background_workers',
  'telegram_alerts_enabled',
  'espn_timeout_seconds',
  'enrichment_cache_ttl_live',
  'pending_enrichment_enabled',
  'pending_enrichment_interval_seconds',
  'jwt_expire_minutes',
];

const FLAG_LABELS: Record<string, string> = {
  enable_background_workers: 'Workers en segundo plano',
  telegram_alerts_enabled: 'Alertas Telegram',
  espn_timeout_seconds: 'Timeout ESPN (s)',
  enrichment_cache_ttl_live: 'TTL caché en vivo (s)',
  pending_enrichment_enabled: 'Enriquecimiento pendiente',
  pending_enrichment_interval_seconds: 'Intervalo enriquecimiento (s)',
  jwt_expire_minutes: 'Expiración JWT (min)',
};

interface Props {
  flags: Record<string, boolean | number>;
}

export function AdminSystemFlagsCard({ flags }: Props) {
  const orderedKeys = [
    ...FLAG_ORDER.filter((key) => key in flags),
    ...Object.keys(flags).filter((key) => !FLAG_ORDER.includes(key)),
  ];
  const entries = orderedKeys.map((key) => [key, flags[key]] as const);

  return (
    <div className="min-w-0 bg-slate-950/65 backdrop-blur-md border border-white/[0.08] rounded-xl">
      <div className="px-5 py-4 border-b border-slate-800">
        <p className="text-[11px] uppercase tracking-[0.16em] text-slate-400">
          Flags de configuración
        </p>
        <p className="text-xs text-slate-400 mt-1">
          Valores sanitizados (solo booleanos y números, sin secretos).
        </p>
      </div>
      <div className="px-5 py-4">
        {entries.length === 0 ? (
          <p className="text-xs text-slate-400 py-4 text-center">Sin flags disponibles.</p>
        ) : (
          <div className="divide-y divide-slate-800">
            {entries.map(([key, value]) => {
              const label = FLAG_LABELS[key];
              const isBoolean = typeof value === 'boolean';
              return (
                <div
                  key={key}
                  className="flex items-center justify-between gap-3 py-2.5 min-w-0"
                >
                  <div className="min-w-0">
                    <p className="text-sm text-white truncate" title={label ?? key}>
                      {label ?? key}
                    </p>
                    {label && (
                      <p className="text-[11px] font-mono text-slate-400 truncate" title={key}>
                        {key}
                      </p>
                    )}
                  </div>
                  <span
                    className={cn(
                      'flex-shrink-0 text-[11px] font-medium uppercase tracking-[0.1em] tabular-nums',
                      isBoolean
                        ? value
                          ? 'text-emerald-400'
                          : 'text-slate-400'
                        : 'text-white'
                    )}
                  >
                    {isBoolean ? (value ? 'Activado' : 'Desactivado') : String(value)}
                  </span>
                </div>
              );
            })}
          </div>
        )}
      </div>
    </div>
  );
}
