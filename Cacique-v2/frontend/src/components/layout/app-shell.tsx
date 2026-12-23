'use client';

import { Suspense, type ReactNode } from 'react';
import { SidebarProvider, useSidebar } from './sidebar-context';
import { Sidebar } from './sidebar';
import { Header } from './header';
import { ChatWidget } from './chat-widget';
import { Skeleton } from '@/components/ui/skeleton';
import { cn } from '@/lib/utils';

function SidebarFallback() {
  return (
    <aside className="fixed left-0 top-0 z-40 h-screen w-64 bg-slate-950 border-r border-slate-800">
      <div className="h-16 px-4 border-b border-slate-800" />
      <nav className="flex-1 px-3 py-4 space-y-1 overflow-y-auto">
        {[...Array(5)].map((_, i) => (
          <Skeleton key={`sidebar-skeleton-${i}`} className="h-10 w-full" />
        ))}
      </nav>
    </aside>
  );
}

function HeaderFallback() {
  return (
    <header className="fixed top-0 left-64 right-0 z-30 h-16 bg-slate-950/80 backdrop-blur-md border-b border-slate-800">
      <Skeleton className="h-16 w-full" />
    </header>
  );
}

function ChatWidgetFallback() {
  return (
    <div className="fixed bottom-6 right-6 z-50 w-14 h-14 rounded-full bg-slate-800 animate-pulse" />
  );
}

function AppShellInner({ children }: { children: ReactNode }) {
  const { collapsed } = useSidebar();

  return (
    <>
      <div className="flex h-screen overflow-hidden">
        <Suspense fallback={<SidebarFallback />}>
          <Sidebar />
        </Suspense>
        <div className="flex-1 flex flex-col overflow-hidden">
          <Suspense fallback={<HeaderFallback />}>
            <Header />
          </Suspense>
          <main
            className={cn(
              'flex-1 overflow-y-auto pt-16 pr-6 pb-6 transition-all duration-300',
              collapsed ? 'pl-20' : 'pl-64'
            )}
          >
            {children}
          </main>
        </div>
      </div>
      <Suspense fallback={<ChatWidgetFallback />}>
        <ChatWidget />
      </Suspense>
    </>
  );
}

export function AppShell({ children }: { children: ReactNode }) {
  return (
    <SidebarProvider>
      <AppShellInner>{children}</AppShellInner>
    </SidebarProvider>
  );
}
