'use client';

import { createContext, useContext, useState, ReactNode, HTMLAttributes } from 'react';
import { cn } from '@/lib/utils';

interface TabsContextType {
  activeTab: string;
  setActiveTab: (tab: string) => void;
}

const TabsContext = createContext<TabsContextType | null>(null);

interface TabsProviderProps {
  children: ReactNode;
  defaultValue?: string;
  value?: string;
  onValueChange?: (value: string) => void;
}

export function TabsProvider({ children, defaultValue = '', value, onValueChange }: TabsProviderProps) {
  const isControlled = value !== undefined;
  const [uncontrolledTab, setUncontrolledTab] = useState(defaultValue);
  
  const activeTab = isControlled ? value : uncontrolledTab;
  const setActiveTab = isControlled ? onValueChange! : setUncontrolledTab;
  
  return (
    <TabsContext.Provider value={{ activeTab, setActiveTab }}>
      {children}
    </TabsContext.Provider>
  );
}

export function useTabs() {
  const context = useContext(TabsContext);
  if (!context) throw new Error('Tabs components must be used within TabsProvider');
  return context;
}

export function TabsList({ children, className, ...props }: HTMLAttributes<HTMLDivElement>) {
  return (
    <div
      role="tablist"
      className={cn('flex gap-1 p-1 bg-slate-800/50 rounded-lg', className)}
      {...props}
    >
      {children}
    </div>
  );
}

interface TabTriggerProps extends HTMLAttributes<HTMLButtonElement> {
  value: string;
  disabled?: boolean;
}

export function TabTrigger({ children, value, disabled, className, ...props }: TabTriggerProps) {
  const { activeTab, setActiveTab } = useTabs();
  const isActive = activeTab === value;

  return (
    <button
      role="tab"
      aria-selected={isActive}
      aria-controls={`panel-${value}`}
      id={`tab-${value}`}
      disabled={disabled}
      onClick={() => !disabled && setActiveTab(value)}
      className={cn(
        'flex items-center gap-1.5 px-4 py-2 text-sm font-medium rounded-md transition-all duration-200',
        'focus:outline-none focus:ring-2 focus:ring-emerald-500/50',
        isActive
          ? 'bg-emerald-600/20 text-emerald-400 shadow-sm'
          : 'text-slate-400 hover:text-white hover:bg-slate-700/50',
        disabled && 'opacity-50 cursor-not-allowed',
        className
      )}
      {...props}
    >
      {children}
    </button>
  );
}

interface TabContentProps extends HTMLAttributes<HTMLDivElement> {
  value: string;
}

export function TabContent({ children, value, className, ...props }: TabContentProps) {
  const { activeTab } = useTabs();
  if (activeTab !== value) return null;

  return (
    <div
      role="tabpanel"
      id={`panel-${value}`}
      aria-labelledby={`tab-${value}`}
      className={cn('animate-fade-in', className)}
      {...props}
    >
      {children}
    </div>
  );
}