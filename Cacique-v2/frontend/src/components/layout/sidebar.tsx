'use client';

import Link from 'next/link';
import { usePathname } from 'next/navigation';
import { cn } from '@/lib/utils';
import {
  LayoutDashboard,
  Trophy,
  Users,
  Star,
  Newspaper,
  User,
  BarChart3,
  Bot,
  ChevronLeft,
  Shield,
  Flag,
} from 'lucide-react';
import { useFavorites } from '@/lib/favorites-context';
import { useAuth } from '@/lib/auth-context';
import { useSidebar } from './sidebar-context';

const navigation = [
  { name: 'En Vivo & Partidos', href: '/', icon: LayoutDashboard },
  { name: 'Competiciones', href: '/competitions', icon: Trophy },
  { name: 'Equipos', href: '/teams', icon: Users },
  { name: 'Mis Equipos', href: '/my-teams', icon: Star },
  { name: 'Noticias', href: '/noticias', icon: Newspaper },
  { name: 'Perfil', href: '/profile', icon: User },
  { name: 'Reportes & Elo', href: '/reports', icon: BarChart3 },
  { name: 'Asistente Cacique', href: '/chat', icon: Bot },
];

export function Sidebar() {
  const pathname = usePathname();
  const { collapsed, toggleCollapsed } = useSidebar();
  const { favoriteCount } = useFavorites();
  const { user } = useAuth();
  const navItems = [
    ...navigation,
    ...(user ? [{ name: 'Reportes', href: '/reportes', icon: Flag }] : []),
    ...(user?.es_admin ? [{ name: 'Administración', href: '/admin', icon: Shield }] : []),
  ];

  return (
    <aside
      className={cn(
        'fixed left-0 top-0 z-40 h-screen bg-slate-950 border-r border-slate-800 transition-all duration-300 flex flex-col overflow-hidden',
        collapsed ? 'w-20' : 'w-64'
      )}
      aria-label="Navegación principal"
    >
      {/* Fondo: bandera de hinchas (GIF) + overlay slate-950 para legibilidad */}
      <div className="absolute inset-0 overflow-hidden pointer-events-none" aria-hidden="true">
        <img
          src="/images/fan-flag.gif"
          alt=""
          className="absolute inset-0 w-full h-full object-cover object-center pointer-events-none select-none motion-reduce:hidden"
        />
        <div className="absolute inset-0 bg-gradient-to-b from-slate-950/88 via-slate-950/76 to-slate-950/92" />
      </div>

      {/* Logo / Brand */}
      <div className="relative z-10 flex items-center justify-between h-16 px-4 border-b border-slate-800">
        {!collapsed && (
          <Link href="/" className="flex items-center gap-3" aria-label="Cacique v2 - Inicio">
            <img src="/images/cacique-logo.png" alt="Cacique" className="w-9 h-9 shrink-0 object-contain" />
            <span className="font-bold text-white text-lg tracking-tight">Cacique</span>
          </Link>
        )}
        <button
          onClick={toggleCollapsed}
          className="p-1.5 rounded-lg text-slate-400 hover:text-white hover:bg-slate-800 transition-colors"
          aria-label={collapsed ? 'Expandir menú' : 'Contraer menú'}
          title={collapsed ? 'Expandir menú' : 'Contraer menú'}
          aria-expanded={!collapsed}
        >
          <ChevronLeft
            className={cn('w-5 h-5 transition-transform duration-300', collapsed && 'rotate-180')}
            aria-hidden="true"
          />
        </button>
      </div>

      {/* Navigation */}
      <nav className="relative z-10 flex-1 px-3 py-4 space-y-1 overflow-y-auto" aria-label="Menú principal">
        {navItems.map((item) => {
          const isActive = pathname === item.href || (item.href !== '/' && pathname.startsWith(item.href));
          const showBadge = item.name === 'Mis Equipos' && favoriteCount > 0 && !collapsed;
          return (
            <Link
              key={`nav-${item.href}`}
              href={item.href}
              className={cn(
                'flex items-center gap-3 px-3 py-2.5 rounded-lg text-sm font-medium transition-all duration-200',
                'focus:outline-none focus:ring-2 focus:ring-emerald-500/50 focus:ring-offset-2 focus:ring-offset-slate-950',
                isActive
                  ? 'bg-emerald-600/20 text-emerald-400'
                  : 'text-slate-400 hover:text-white hover:bg-slate-800/50',
                collapsed && 'justify-center px-2'
              )}
              aria-current={isActive ? 'page' : undefined}
              title={collapsed ? item.name : undefined}
            >
              <item.icon className="w-5 h-5 flex-shrink-0" aria-hidden="true" />
              {!collapsed && <span>{item.name}</span>}
              {showBadge && (
                <span className="ml-auto h-5 min-w-5 px-1.5 rounded-full bg-emerald-500 text-[10px] font-bold text-slate-950 text-center leading-5">
                  {favoriteCount}
                </span>
              )}
            </Link>
          );
        })}
      </nav>

      {/* Bottom info */}
      <div className={cn('relative z-10 p-4 border-t border-slate-800', collapsed && 'hidden')}>
        <p className="text-xs text-slate-500 text-center">
          Night Stadium Analytics
        </p>
      </div>
    </aside>
  );
}
