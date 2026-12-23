'use client';

import { useState } from 'react';
import { usePathname, useRouter } from 'next/navigation';
import { User, LogOut, ChevronDown, Flag } from 'lucide-react';
import { useAuth } from '@/lib/auth-context';
import { Button } from '@/components/ui/button';
import { Avatar } from '@/components/ui/avatar';
import { ReportProblemDialog } from '@/components/layout/ReportProblemDialog';
import {
  DropdownMenu,
  DropdownMenuTrigger,
  DropdownMenuContent,
  DropdownMenuLabel,
  DropdownMenuSeparator,
  DropdownMenuItem,
} from '@/components/ui/dropdown-menu';
import Link from 'next/link';

export function UserMenu() {
  const { user, logout, isAuthenticated } = useAuth();
  const [reportOpen, setReportOpen] = useState(false);
  const router = useRouter();
  const pathname = usePathname();

  const handleLogout = () => {
    logout();
    localStorage.removeItem('cacique_token');
    localStorage.removeItem('cacique_user');
    if (pathname === '/') {
      window.location.reload();
    } else {
      router.push('/');
    }
  };

  if (!isAuthenticated) {
    return (
      <Link href="/login">
        <Button variant="primary" size="sm">
          Iniciar sesión
        </Button>
      </Link>
    );
  }

  return (
    <>
      <DropdownMenu>
        <DropdownMenuTrigger asChild>
          <Button variant="ghost" size="icon" className="relative h-9 w-9 rounded-full p-0">
            <Avatar src={null} fallback={user?.nombre_usuario?.slice(0, 1).toUpperCase() || 'U'} size="sm" />
            <span className="absolute -right-1 -bottom-1 flex h-2 w-2 items-center justify-center">
              <ChevronDown className="w-2.5 h-2.5 text-slate-400" />
            </span>
          </Button>
        </DropdownMenuTrigger>
        <DropdownMenuContent align="end" className="min-w-[200px]">
          <DropdownMenuLabel className="font-semibold text-emerald-400">
            {user?.nombre_usuario || 'Usuario'}
          </DropdownMenuLabel>
          <p className="px-4 py-1 text-xs text-slate-400 truncate">
            {user?.correo || ''}
          </p>
          <DropdownMenuSeparator />
          <DropdownMenuItem
            onClick={() => {
              router.push('/profile');
            }}
          >
            <User className="w-4 h-4 mr-2 text-emerald-400" /> Mi Perfil
          </DropdownMenuItem>
          <DropdownMenuItem
            onClick={() => {
              setReportOpen(true);
            }}
          >
            <Flag className="w-4 h-4 mr-2 text-amber-400" /> Reportar problema
          </DropdownMenuItem>
          <DropdownMenuSeparator />
          <DropdownMenuItem
            onClick={handleLogout}
            className="text-red-400 hover:text-red-300 hover:bg-red-500/10"
          >
            <LogOut className="w-4 h-4 mr-2" /> Cerrar sesión
          </DropdownMenuItem>
        </DropdownMenuContent>
      </DropdownMenu>
      {reportOpen && <ReportProblemDialog onClose={() => setReportOpen(false)} />}
    </>
  );
}
