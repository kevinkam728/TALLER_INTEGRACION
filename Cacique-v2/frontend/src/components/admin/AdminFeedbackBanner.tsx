'use client';

import type { ReactNode } from 'react';
import { cn } from '@/lib/utils';

interface Props {
  type: 'ok' | 'error';
  children: ReactNode;
  className?: string;
}

export function AdminFeedbackBanner({ type, children, className }: Props) {
  return (
    <div
      role={type === 'error' ? 'alert' : 'status'}
      className={cn(
        'text-xs rounded-md px-3 py-2 border break-words',
        type === 'ok'
          ? 'bg-emerald-400/10 border-emerald-500/25 text-emerald-400'
          : 'bg-red-500/10 border-red-500/25 text-red-400',
        className
      )}
    >
      {children}
    </div>
  );
}
