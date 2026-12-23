'use client';

import { useState } from 'react';
import { Trophy } from 'lucide-react';
import { cn } from '@/lib/utils';

export interface CompetitionLogoProps {
  src?: string | null;
  name?: string | null;
  size?: 'sm' | 'md' | 'lg';
  className?: string;
}

const containerSizes = {
  sm: 'h-9 w-9 rounded-lg p-1.5',
  md: 'h-10 w-10 rounded-lg p-1.5',
  lg: 'h-12 w-12 rounded-xl p-2',
};

const iconSizes = {
  sm: 'h-4 w-4',
  md: 'h-5 w-5',
  lg: 'h-6 w-6',
};

/**
 * Logo de competición/liga/copa con fondo claro uniforme para que los PNG
 * oscuros o transparentes de ESPN se vean nítidos sobre el tema oscuro.
 */
export function CompetitionLogo({ src, name, size = 'md', className }: CompetitionLogoProps) {
  // Guardamos qué src falló para resetear el estado si cambia el logo (ej: cambiar de competición).
  const [failedSrc, setFailedSrc] = useState<string | null>(null);
  const showImage = Boolean(src) && failedSrc !== src;

  return (
    <span
      className={cn(
        'flex shrink-0 items-center justify-center bg-white/95 shadow-sm ring-1 ring-white/20',
        containerSizes[size],
        className
      )}
    >
      {showImage ? (
        <img
          src={src ?? undefined}
          alt={name ? `Logo de ${name}` : 'Logo de competición'}
          className="h-full w-full object-contain"
          onError={() => setFailedSrc(src ?? null)}
        />
      ) : (
        <Trophy className={cn('text-slate-800', iconSizes[size])} />
      )}
    </span>
  );
}
