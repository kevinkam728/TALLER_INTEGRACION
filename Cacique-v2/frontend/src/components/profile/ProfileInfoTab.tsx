'use client';

import { useState } from 'react';
import { User } from 'lucide-react';
import { useAuth } from '@/lib/auth-context';
import { api } from '@/lib/api';
import { Input } from '@/components/ui/input';
import { Button } from '@/components/ui/button';
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card';
import type { UserResponse } from '@/lib/types';

interface ProfileInfoTabProps {
  user: UserResponse;
}

export function ProfileInfoTab({ user }: ProfileInfoTabProps) {
  const { updateUser } = useAuth();
  const [form, setForm] = useState({ nombre_usuario: user.nombre_usuario, correo: user.correo });
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [success, setSuccess] = useState<string | null>(null);

  const hasChanges =
    form.nombre_usuario !== user.nombre_usuario || form.correo !== user.correo;

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    setSuccess(null);
    setLoading(true);

    const nombre_usuario = form.nombre_usuario.trim();
    const correo = form.correo.trim().toLowerCase();

    if (!nombre_usuario || nombre_usuario.length < 3 || nombre_usuario.length > 50) {
      setError('El nombre de usuario debe tener entre 3 y 50 caracteres');
      setLoading(false);
      return;
    }
    if (!correo || !/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(correo)) {
      setError('Ingresá un correo electrónico válido');
      setLoading(false);
      return;
    }

    try {
      const response = await api.updateProfile({ nombre_usuario, correo });
      updateUser(response.user);
      setForm({
        nombre_usuario: response.user.nombre_usuario,
        correo: response.user.correo,
      });
      setSuccess('Perfil actualizado correctamente');
    } catch (err) {
      const message = err instanceof Error ? err.message : 'Error al actualizar el perfil';
      if (message.includes('409') || message.includes('ya') || message.includes('Ya')) {
        setError('El nombre de usuario o el correo ya están en uso');
      } else {
        setError(message);
      }
    } finally {
      setLoading(false);
    }
  };

  return (
    <Card className="p-6">
      <CardHeader>
        <CardTitle className="flex items-center gap-2">
          <User className="w-5 h-5 text-emerald-400" />
          Información personal
        </CardTitle>
        <p className="text-sm text-slate-400">
          Actualizá tu nombre visible y tu correo de acceso.
        </p>
      </CardHeader>
      <CardContent className="space-y-4">
        {error && (
          <div className="p-3 bg-red-500/10 border border-red-500/30 rounded-lg text-red-400 text-sm" role="alert">
            {error}
          </div>
        )}
        {success && (
          <div className="p-3 bg-emerald-500/10 border border-emerald-500/30 rounded-lg text-emerald-400 text-sm" role="status">
            {success}
          </div>
        )}
        <form onSubmit={handleSubmit} className="space-y-4">
          <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
            <Input
              label="Nombre de usuario"
              type="text"
              placeholder="miusuario"
              value={form.nombre_usuario}
              onChange={(e) => setForm({ ...form, nombre_usuario: e.target.value })}
              required
              minLength={3}
              maxLength={50}
              disabled={loading}
            />
            <Input
              label="Correo electrónico"
              type="email"
              placeholder="usuario@ejemplo.com"
              value={form.correo}
              onChange={(e) => setForm({ ...form, correo: e.target.value })}
              required
              disabled={loading}
            />
          </div>
          <div className="flex justify-end">
            <Button
              type="submit"
              variant="primary"
              isLoading={loading}
              disabled={!hasChanges || loading}
              className="w-full sm:w-auto"
            >
              Guardar cambios
            </Button>
          </div>
        </form>
      </CardContent>
    </Card>
  );
}
