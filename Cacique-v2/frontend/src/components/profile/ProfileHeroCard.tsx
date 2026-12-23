'use client';

import { LogOut } from 'lucide-react';
import { useAuth } from '@/lib/auth-context';
import { useFavorites } from '@/lib/favorites-context';
import { Badge } from '@/components/ui/badge';
import { Button } from '@/components/ui/button';
import { Card } from '@/components/ui/card';
import { cn } from '@/lib/utils';
import type { UserResponse } from '@/lib/types';

interface ProfileHeroCardProps {
  user: UserResponse;
}

export function ProfileHeroCard({ user }: ProfileHeroCardProps) {
  const { logout } = useAuth();
  const { favoriteCount } = useFavorites();

  const handleLogout = () => {
    logout();
    localStorage.removeItem('cacique_token');
    localStorage.removeItem('cacique_user');
    window.location.href = '/';
  };

  const memberSince = user.fecha_registro
    ? new Intl.DateTimeFormat('es-AR', { month: 'long', year: 'numeric' })
        .format(new Date(user.fecha_registro))
        .toLocaleLowerCase('es-AR')
    : null;

  const initial = (user.nombre_usuario?.trim() || user.correo?.trim() || 'U')
    .charAt(0)
    .toUpperCase();

  return (
    <Card className={cn('bg-slate-950/65 backdrop-blur-md border border-white/[0.08] rounded-xl p-6')}>
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4">
        <div className="flex items-center gap-4 min-w-0">
          <div className="flex h-14 w-14 shrink-0 items-center justify-center rounded-full bg-emerald-600/20 border border-emerald-500/40 text-emerald-400 text-xl font-bold">
            {initial}
          </div>
          <div className="min-w-0">
            <h2 className="text-xl font-bold text-white truncate">{user.nombre_usuario}</h2>
            <div className="flex flex-wrap items-center gap-2 mt-1.5">
              {user.es_admin && (
                <Badge variant="success" size="sm">
                  Administrador
                </Badge>
              )}
              <Badge variant="info" size="sm">
                {favoriteCount} {favoriteCount === 1 ? 'equipo favorito' : 'equipos favoritos'}
              </Badge>
            </div>
            <p className="text-sm text-slate-400 truncate mt-1.5">{user.correo}</p>
            {memberSince && (
              <p className="text-xs text-slate-500 mt-0.5">Miembro desde {memberSince}</p>
            )}
          </div>
        </div>
        <Button variant="outline" size="sm" onClick={handleLogout} className="shrink-0 gap-2 self-start sm:self-center">
          <LogOut className="w-4 h-4" /> Cerrar sesión
        </Button>
      </div>
    </Card>
  );
}
