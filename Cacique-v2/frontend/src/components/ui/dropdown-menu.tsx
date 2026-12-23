'use client';

import { createContext, useContext, useState, useRef, useEffect, ReactNode, HTMLAttributes, MouseEvent, cloneElement, isValidElement } from 'react';
import { cn } from '@/lib/utils';
import { X, ChevronRight } from 'lucide-react';

interface DropdownMenuContextType {
  open: boolean;
  setOpen: (open: boolean) => void;
  triggerRef: React.RefObject<HTMLButtonElement | null>;
  contentRef: React.RefObject<HTMLDivElement | null>;
}

const DropdownMenuContext = createContext<DropdownMenuContextType | null>(null);

function useDropdownMenu() {
  const context = useContext(DropdownMenuContext);
  if (!context) throw new Error('DropdownMenu components must be used within DropdownMenu');
  return context;
}

export function DropdownMenu({ children }: { children: ReactNode }) {
  const [open, setOpen] = useState(false);
  const triggerRef = useRef<HTMLButtonElement>(null);
  const contentRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    function handleClickOutside(event: Event) {
      if (
        contentRef.current &&
        !contentRef.current.contains(event.target as Node) &&
        triggerRef.current &&
        !triggerRef.current.contains(event.target as Node)
      ) {
        setOpen(false);
      }
    }

    document.addEventListener('mousedown', handleClickOutside);
    return () => document.removeEventListener('mousedown', handleClickOutside);
  }, []);

  return (
    <DropdownMenuContext.Provider value={{ open, setOpen, triggerRef, contentRef }}>
      {children}
    </DropdownMenuContext.Provider>
  );
}

export function DropdownMenuTrigger({ children, className, asChild, ...props }: HTMLAttributes<HTMLButtonElement> & { asChild?: boolean }) {
  const { open, setOpen, triggerRef } = useDropdownMenu();

  const triggerProps = {
    ref: triggerRef,
    type: 'button' as const,
    onClick: () => setOpen(!open),
    'aria-expanded': open,
    'aria-haspopup': 'menu' as const,
    'data-dropdown-trigger': '',
    className: cn('flex items-center gap-2', className),
    ...props,
  };

  if (asChild && isValidElement(children)) {
    return cloneElement(children as React.ReactElement, triggerProps);
  }

  return (
    <button {...triggerProps}>
      {children}
    </button>
  );
}

export function DropdownMenuContent({ children, className, align = 'end', ...props }: HTMLAttributes<HTMLDivElement> & { align?: 'start' | 'end' }) {
  const { open, setOpen, contentRef } = useDropdownMenu();
  const [position, setPosition] = useState({ top: 0, left: 0 });

  useEffect(() => {
    if (!open) return;

    const trigger = document.querySelector('[data-dropdown-trigger]');
    const content = contentRef.current;
    if (!trigger || !content) return;

    const triggerRect = trigger.getBoundingClientRect();
    const contentRect = content.getBoundingClientRect();

    let left = triggerRect.left;
    if (align === 'end') {
      left = triggerRect.right - contentRect.width;
    }

    setPosition({
      top: triggerRect.bottom + 4,
      left: Math.max(8, Math.min(left, window.innerWidth - contentRect.width - 8)),
    });
  }, [open, align]);

  if (!open) return null;

  return (
    <div
      ref={contentRef}
      role="menu"
      style={{ position: 'fixed', top: position.top, left: position.left, zIndex: 50 }}
      className={cn(
        'bg-slate-900 border border-slate-800 rounded-lg shadow-xl shadow-black/30 min-w-[180px] py-1 animate-slide-in',
        className
      )}
      {...props}
    >
      {children}
    </div>
  );
}

export function DropdownMenuItem({ children, className, onClick, disabled, ...props }: HTMLAttributes<HTMLButtonElement> & { onClick?: () => void; disabled?: boolean }) {
  const { setOpen } = useDropdownMenu();

  return (
    <button
      role="menuitem"
      tabIndex={-1}
      disabled={disabled}
      onClick={() => {
        if (!disabled) {
          onClick?.();
          setOpen(false);
        }
      }}
      className={cn(
        'w-full px-4 py-2 text-left text-sm text-slate-300',
        'hover:bg-slate-800 hover:text-white',
        'focus:outline-none focus:bg-slate-800 focus:text-white',
        'disabled:opacity-50 disabled:cursor-not-allowed',
        'transition-colors duration-150',
        className
      )}
      {...props}
    >
      {children}
    </button>
  );
}

export function DropdownMenuSeparator({ className, ...props }: HTMLAttributes<HTMLDivElement>) {
  return (
    <div role="separator" className={cn('h-px bg-slate-800 my-1', className)} {...props} />
  );
}

export function DropdownMenuLabel({ children, className, ...props }: HTMLAttributes<HTMLDivElement>) {
  return (
    <div className={cn('px-4 py-2 text-xs font-semibold text-slate-500 uppercase tracking-wider', className)} {...props}>
      {children}
    </div>
  );
}