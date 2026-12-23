'use client';

import { Button } from '@/components/ui/button';
import { ChevronLeft, ChevronRight } from 'lucide-react';

interface Props {
  total: number;
  limit: number;
  offset: number;
  onOffsetChange: (offset: number) => void;
  disabled?: boolean;
}

export function AdminPagination({ total, limit, offset, onOffsetChange, disabled }: Props) {
  if (total <= 0) return null;

  const page = Math.floor(offset / limit) + 1;
  const totalPages = Math.max(1, Math.ceil(total / limit));
  const from = offset + 1;
  const to = Math.min(offset + limit, total);

  return (
    <div className="flex flex-wrap items-center justify-between gap-2">
      <p className="text-xs text-slate-400 tabular-nums">
        Mostrando {from}–{to} de {total}
      </p>
      <div className="flex items-center gap-2">
        <Button
          size="sm"
          variant="outline"
          onClick={() => onOffsetChange(Math.max(0, offset - limit))}
          disabled={disabled || offset === 0}
        >
          <ChevronLeft className="w-4 h-4" strokeWidth={1.5} aria-hidden="true" />
          Anterior
        </Button>
        <span className="text-xs text-slate-300 tabular-nums whitespace-nowrap">
          Página {page} de {totalPages}
        </span>
        <Button
          size="sm"
          variant="outline"
          onClick={() => onOffsetChange(offset + limit)}
          disabled={disabled || offset + limit >= total}
        >
          Siguiente
          <ChevronRight className="w-4 h-4" strokeWidth={1.5} aria-hidden="true" />
        </Button>
      </div>
    </div>
  );
}
