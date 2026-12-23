'use client';

import { useEffect, useMemo, useRef } from 'react';
import { addDays, differenceInCalendarDays, format, parse } from 'date-fns';
import { es } from 'date-fns/locale';
import { Calendar, ChevronLeft, ChevronRight } from 'lucide-react';
import { cn } from '@/lib/utils';

const parseIsoDate = (isoDate: string) => parse(isoDate, 'yyyy-MM-dd', new Date());
const formatIsoDate = (date: Date) => format(date, 'yyyy-MM-dd');
const shiftIsoDate = (isoDate: string, days: number) =>
  formatIsoDate(addDays(parseIsoDate(isoDate), days));

function getDayLabel(isoDate: string, todayISO: string): string {
  if (todayISO) {
    const diff = differenceInCalendarDays(parseIsoDate(isoDate), parseIsoDate(todayISO));
    if (diff === 0) return 'Hoy';
    if (diff === -1) return 'Ayer';
    if (diff === 1) return 'Mañana';
  }
  return format(parseIsoDate(isoDate), 'EEE', { locale: es }).replace('.', '').toUpperCase();
}

interface DateCalendarBarProps {
  selectedDate: string;
  todayISO: string;
  onDateChange: (isoDate: string) => void;
}

export function DateCalendarBar({ selectedDate, todayISO, onDateChange }: DateCalendarBarProps) {
  const dateInputRef = useRef<HTMLInputElement>(null);
  const stripRef = useRef<HTMLDivElement>(null);
  const activeDayRef = useRef<HTMLButtonElement>(null);

  const days = useMemo(
    () => Array.from({ length: 7 }, (_, index) => shiftIsoDate(selectedDate, index - 3)),
    [selectedDate]
  );

  const formattedDate = format(parseIsoDate(selectedDate), 'd MMM yyyy', { locale: es });

  const daysFromToday = todayISO
    ? differenceInCalendarDays(parseIsoDate(selectedDate), parseIsoDate(todayISO))
    : 0;
  const showTodayButton = Boolean(todayISO) && Math.abs(daysFromToday) > 1;

  // En mobile la tira de días scrollea horizontalmente: mantener el día activo centrado.
  useEffect(() => {
    const strip = stripRef.current;
    const active = activeDayRef.current;
    if (!strip || !active || strip.scrollWidth <= strip.clientWidth) return;

    const targetLeft = active.offsetLeft - (strip.clientWidth - active.offsetWidth) / 2;
    strip.scrollTo({ left: Math.max(0, targetLeft), behavior: 'smooth' });
  }, [selectedDate]);

  const openDatePicker = () => {
    const input = dateInputRef.current;
    if (!input) return;

    const pickerInput = input as HTMLInputElement & { showPicker?: () => void };
    try {
      if (typeof pickerInput.showPicker === 'function') {
        pickerInput.showPicker();
        return;
      }
    } catch {
      // Algunos navegadores lanzan si el picker no puede abrirse programáticamente.
    }

    input.focus();
    input.click();
  };

  return (
    <div className="flex min-w-0 flex-col gap-2 rounded-xl border border-white/[0.08] bg-slate-950/65 px-2 py-1.5 backdrop-blur-md md:grid md:grid-cols-[1fr_auto_1fr] md:items-center md:gap-3">
      <div className="hidden md:block" aria-hidden="true" />

      <div className="flex min-w-0 items-center justify-center gap-1 md:justify-self-center">
        <button
          type="button"
          onClick={() => onDateChange(shiftIsoDate(selectedDate, -1))}
          className="inline-flex h-9 w-9 shrink-0 items-center justify-center rounded-lg text-slate-400 transition-colors hover:bg-white/[0.06] hover:text-slate-100 focus-visible:outline-none focus-visible:ring-1 focus-visible:ring-emerald-500/50"
          aria-label="Día anterior"
        >
          <ChevronLeft className="h-4 w-4" />
        </button>

        <div
          ref={stripRef}
          className="relative flex min-w-0 flex-1 items-center gap-1 overflow-x-auto scroll-smooth p-0.5 [-ms-overflow-style:none] [scrollbar-width:none] [&::-webkit-scrollbar]:hidden"
        >
          {days.map((isoDate) => {
            const isSelected = isoDate === selectedDate;
            return (
              <button
                key={isoDate}
                ref={isSelected ? activeDayRef : undefined}
                type="button"
                onClick={() => onDateChange(isoDate)}
                aria-current={isSelected ? 'date' : undefined}
                aria-label={format(parseIsoDate(isoDate), "EEEE d 'de' MMMM 'de' yyyy", { locale: es })}
                className={cn(
                  'flex min-w-[60px] shrink-0 flex-col items-center justify-center gap-0.5 rounded-lg px-2 py-1.5 transition-colors focus-visible:outline-none focus-visible:ring-1 focus-visible:ring-emerald-500/50',
                  isSelected
                    ? 'bg-emerald-500/15 text-emerald-300 ring-1 ring-emerald-500/40'
                    : 'text-slate-400 hover:bg-white/[0.05] hover:text-slate-100'
                )}
              >
                <span className="text-[10px] font-medium uppercase leading-none tracking-wider opacity-75">
                  {getDayLabel(isoDate, todayISO)}
                </span>
                <span className="text-sm font-semibold leading-none tabular-nums">
                  {format(parseIsoDate(isoDate), 'd', { locale: es })}
                </span>
              </button>
            );
          })}
        </div>

        <button
          type="button"
          onClick={() => onDateChange(shiftIsoDate(selectedDate, 1))}
          className="inline-flex h-9 w-9 shrink-0 items-center justify-center rounded-lg text-slate-400 transition-colors hover:bg-white/[0.06] hover:text-slate-100 focus-visible:outline-none focus-visible:ring-1 focus-visible:ring-emerald-500/50"
          aria-label="Día siguiente"
        >
          <ChevronRight className="h-4 w-4" />
        </button>
      </div>

      <div className="flex shrink-0 items-center justify-center gap-1.5 md:justify-self-end">
        {showTodayButton && (
          <button
            type="button"
            onClick={() => onDateChange(todayISO)}
            className="whitespace-nowrap rounded-md px-1.5 py-1 text-xs font-medium text-emerald-400 transition-colors hover:text-emerald-300 focus-visible:outline-none focus-visible:ring-1 focus-visible:ring-emerald-500/50"
          >
            Hoy
          </button>
        )}

        <button
          type="button"
          onClick={openDatePicker}
          className="flex h-9 items-center gap-2 whitespace-nowrap rounded-lg border border-white/10 bg-white/[0.04] px-3 text-xs font-medium text-slate-200 transition-colors hover:bg-white/[0.08] focus-visible:outline-none focus-visible:ring-1 focus-visible:ring-emerald-500/50"
          aria-label={`Cambiar fecha (${formattedDate})`}
        >
          <Calendar className="h-4 w-4 text-slate-400" />
          <span className="tabular-nums">{formattedDate}</span>
        </button>

        <input
          ref={dateInputRef}
          type="date"
          value={selectedDate}
          onChange={(event) => {
            if (event.target.value) onDateChange(event.target.value);
          }}
          tabIndex={-1}
          className="sr-only [color-scheme:dark]"
          style={{ colorScheme: 'dark' }}
          aria-label="Seleccionar fecha"
        />
      </div>
    </div>
  );
}
