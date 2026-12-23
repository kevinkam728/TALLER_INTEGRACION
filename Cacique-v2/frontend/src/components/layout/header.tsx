'use client';

import { usePathname } from 'next/navigation';
import { cn } from '@/lib/utils';
import { RotateCcw } from 'lucide-react';
import { useWS } from '@/lib/ws-context';
import { Button } from '@/components/ui/button';
import { UserMenu } from './UserMenu';
import { NotificationsBell } from './notifications-bell';
import { useSidebar } from './sidebar-context';
import { useState } from 'react';

export function Header() {
  const pathname = usePathname();
  const { liveConnected } = useWS();
  const { collapsed } = useSidebar();
  const [syncing, setSyncing] = useState(false);

  const handleSync = async () => {
    if (syncing) return;
    setSyncing(true);
    try {
      // Solicitar a la página (que conoce selectedDate) que sincronice esa fecha
      window.dispatchEvent(new CustomEvent('cacique:sync-requested'));
    } catch (error) {
      console.error('Sync failed:', error);
    } finally {
      setSyncing(false);
    }
  };

  const isHome = pathname === '/';

  return (
    <header
      className={cn(
        'fixed top-0 right-0 z-30 h-16 bg-slate-950/80 backdrop-blur-md border-b border-slate-800 transition-all duration-300',
        collapsed ? 'left-20' : 'left-64'
      )}
    >
      <div className="flex items-center justify-between h-full px-6">
        {/* Left: Page title / WS Status */}
        <div className="flex items-center gap-4">
          {/* WebSocket Status Indicator */}
          <div className="flex items-center gap-2">
            <span className={cn(
              'relative flex h-2 w-2 rounded-full transition-colors',
              liveConnected ? 'bg-emerald-400' : 'bg-red-400'
            )}>
              {liveConnected && (
                <span className="absolute inset-0 rounded-full bg-emerald-400 animate-ping opacity-75" />
              )}
            </span>
            <span className={cn(
              'text-xs font-medium uppercase tracking-wider',
              liveConnected ? 'text-emerald-400' : 'text-red-400'
            )}>
              {liveConnected ? 'EN VIVO' : 'DESCONECTADO'}
            </span>
          </div>

          {/* Page Title */}
          {!isHome && (
            <h1 className="text-lg font-semibold text-white hidden sm:block">
              {getPageTitle(pathname)}
            </h1>
          )}
        </div>

        {/* Right: Actions */}
        <div className="flex items-center gap-3">
          {/* Sync Button - only on home */}
          {isHome && (
            <Button
              variant="outline"
              size="sm"
              onClick={handleSync}
              isLoading={syncing}
              className="gap-1.5"
            >
              <RotateCcw className={cn('w-4 h-4', syncing && 'animate-spin')} />
              <span>{syncing ? 'Sincronizando...' : 'Sincronizar'}</span>
            </Button>
          )}

          {/* Notifications */}
          <NotificationsBell />

          {/* User Menu */}
          <UserMenu />
        </div>
      </div>
    </header>
  );
}

function getPageTitle(pathname: string): string {
  const titles: Record<string, string> = {
    '/competitions': 'Competiciones',
    '/teams': 'Equipos',
    '/my-teams': 'Mis Equipos',
    '/noticias': 'Noticias',
    '/profile': 'Mi Perfil',
    '/reports': 'Reportes & Elo',
    '/reportes': 'Reportes',
    '/admin': 'Administración',
    '/chat': 'Asistente Cacique',
  };
  return titles[pathname] || 'Cacique v2';
}
