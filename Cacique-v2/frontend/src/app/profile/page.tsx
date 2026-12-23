'use client';

import { Suspense, useEffect, useState } from 'react';
import { useRouter, useSearchParams } from 'next/navigation';
import { useAuth } from '@/lib/auth-context';
import type { UserResponse } from '@/lib/types';
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card';
import { Button } from '@/components/ui/button';
import { TabsProvider, TabsList, TabTrigger, TabContent } from '@/components/ui/tabs';
import { User, Lock, Star, Send } from 'lucide-react';
import { ProfileHeroCard } from '@/components/profile/ProfileHeroCard';
import { ProfileInfoTab } from '@/components/profile/ProfileInfoTab';
import { ChangePasswordTab } from '@/components/profile/ChangePasswordTab';
import { DangerZoneCard } from '@/components/profile/DangerZoneCard';
import { ProfileFavoritesTab } from '@/components/profile/ProfileFavoritesTab';
import { ProfileTelegramTab } from '@/components/profile/ProfileTelegramTab';

const VALID_TABS: readonly string[] = ['perfil', 'contrasena', 'favoritos', 'telegram'];

function ProfileTabReader({ onTab }: { onTab: (tab: string) => void }) {
  const searchParams = useSearchParams();
  useEffect(() => {
    const paramTab = searchParams.get('tab');
    if (paramTab && VALID_TABS.includes(paramTab)) {
      onTab(paramTab);
    }
  }, [searchParams, onTab]);
  return null;
}

export default function ProfilePage() {
  const { user, isAuthenticated, isLoading: authLoading } = useAuth();
  const router = useRouter();
  const [profile, setProfile] = useState<UserResponse | null>(null);
  const [activeTab, setActiveTab] = useState('perfil');

  useEffect(() => {
    void Promise.resolve().then(() => {
      if (!authLoading && isAuthenticated && user) {
        setProfile(user);
      }
    });
  }, [authLoading, isAuthenticated, user]);
  if (!isAuthenticated) {
    return (
      <div className="flex items-center justify-center min-h-[400px]">
        <Card className="w-full max-w-md p-6">
          <CardHeader className="text-center">
            <CardTitle>Iniciá sesión para ver tu perfil</CardTitle>
            <p className="text-slate-400 text-sm mt-1">
              Accedé para gestionar tu cuenta, favoritos y preferencias.
            </p>
          </CardHeader>
          <CardContent className="pt-6">
            <Button
              className="w-full"
              onClick={() => router.push('/login?next=/profile')}
            >
              Iniciar sesión
            </Button>
          </CardContent>
        </Card>
      </div>
    );
  }

  if (!profile) {
    return null;
  }

  return (
    <div className="max-w-4xl mx-auto space-y-6">
      <Suspense fallback={null}>
        <ProfileTabReader onTab={setActiveTab} />
      </Suspense>
      <TabsProvider value={activeTab} onValueChange={setActiveTab}>
        <div className="space-y-6">
          <div>
            <h1 className="text-2xl font-bold text-white">Mi Perfil</h1>
            <p className="text-slate-400 mt-1">
              Gestioná tu cuenta, preferencias y equipos favoritos.
            </p>
          </div>

          <ProfileHeroCard user={profile} />

          <TabsList className="w-full max-w-md">
            <TabTrigger value="perfil" className="flex items-center gap-2">
              <User className="w-4 h-4" /> Perfil
            </TabTrigger>
            <TabTrigger value="contrasena" className="flex items-center gap-2">
              <Lock className="w-4 h-4" /> Contraseña
            </TabTrigger>
            <TabTrigger value="favoritos" className="flex items-center gap-2">
              <Star className="w-4 h-4" /> Favoritos
            </TabTrigger>
            <TabTrigger value="telegram" className="flex items-center gap-2">
              <Send className="w-4 h-4" /> Telegram
            </TabTrigger>
          </TabsList>

          <TabContent value="perfil" className="mt-4">
            <ProfileInfoTab user={profile} />
          </TabContent>

          <TabContent value="contrasena" className="mt-4">
            <ChangePasswordTab />
          </TabContent>

          <TabContent value="favoritos" className="mt-4">
            <ProfileFavoritesTab onSwitchToTelegram={() => setActiveTab('telegram')} />
          </TabContent>

          <TabContent value="telegram" className="mt-4">
            <ProfileTelegramTab />
          </TabContent>

          <DangerZoneCard />
        </div>
      </TabsProvider>
    </div>
  );
}
