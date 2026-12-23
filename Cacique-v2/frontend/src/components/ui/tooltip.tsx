'use client';

import { createContext, useContext, useState, useRef, useEffect, ReactNode, HTMLAttributes } from 'react';
import { cn } from '@/lib/utils';

interface TooltipContextType {
  open: boolean;
  setOpen: (open: boolean) => void;
  triggerRef: React.RefObject<HTMLDivElement | null>;
}

const TooltipContext = createContext<TooltipContextType | null>(null);

function useTooltip() {
  const context = useContext(TooltipContext);
  if (!context) throw new Error('Tooltip components must be used within TooltipProvider');
  return context;
}

export function TooltipProvider({ children }: { children: ReactNode }) {
  const [open, setOpen] = useState(false);
  const triggerRef = useRef<HTMLDivElement>(null);

  return (
    <TooltipContext.Provider value={{ open, setOpen, triggerRef }}>
      {children}
    </TooltipContext.Provider>
  );
}

export function TooltipTrigger({ children, className, ...props }: HTMLAttributes<HTMLDivElement>) {
  const { open, setOpen, triggerRef } = useTooltip();

  return (
    <div
      ref={triggerRef}
      onMouseEnter={() => setOpen(true)}
      onMouseLeave={() => setOpen(false)}
      onFocus={() => setOpen(true)}
      onBlur={() => setOpen(false)}
      className={cn('inline-block', className)}
      {...props}
    >
      {children}
    </div>
  );
}

export function TooltipContent({ children, className, side = 'top', align = 'center', ...props }: HTMLAttributes<HTMLDivElement> & { side?: 'top' | 'bottom' | 'left' | 'right'; align?: 'start' | 'center' | 'end' }) {
  const { open, triggerRef } = useTooltip();
  const contentRef = useRef<HTMLDivElement>(null);
  const [position, setPosition] = useState({ top: 0, left: 0 });

  useEffect(() => {
    if (!open) return;

    const trigger = triggerRef.current;
    const content = contentRef.current;
    if (!trigger || !content) return;

    const triggerRect = trigger.getBoundingClientRect();
    const contentRect = content.getBoundingClientRect();

    let top = 0;
    let left = 0;

    const gap = 8;

    switch (side) {
      case 'top':
        top = triggerRect.top - contentRect.height - gap;
        if (align === 'start') left = triggerRect.left;
        else if (align === 'end') left = triggerRect.right - contentRect.width;
        else left = triggerRect.left + (triggerRect.width - contentRect.width) / 2;
        break;
      case 'bottom':
        top = triggerRect.bottom + gap;
        if (align === 'start') left = triggerRect.left;
        else if (align === 'end') left = triggerRect.right - contentRect.width;
        else left = triggerRect.left + (triggerRect.width - contentRect.width) / 2;
        break;
      case 'left':
        left = triggerRect.left - contentRect.width - gap;
        top = triggerRect.top + (triggerRect.height - contentRect.height) / 2;
        break;
      case 'right':
        left = triggerRect.right + gap;
        top = triggerRect.top + (triggerRect.height - contentRect.height) / 2;
        break;
    }

    setPosition({
      top: Math.max(8, Math.min(top, window.innerHeight - contentRect.height - 8)),
      left: Math.max(8, Math.min(left, window.innerWidth - contentRect.width - 8)),
    });
  }, [open, side, align]);

  if (!open) return null;

  return (
    <div
      ref={contentRef}
      role="tooltip"
      style={{ position: 'fixed', top: position.top, left: position.left, zIndex: 50 }}
      className={cn(
        'bg-slate-900 border border-slate-800 rounded-lg px-3 py-1.5 text-sm text-slate-200 shadow-xl shadow-black/30 whitespace-nowrap animate-fade-in',
        className
      )}
      {...props}
    >
      {children}
    </div>
  );
}