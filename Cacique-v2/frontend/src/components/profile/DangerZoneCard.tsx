'use client';

import { useState } from 'react';
import { createPortal } from 'react-dom';
import { AlertCircle, Trash2 } from 'lucide-react';
import { useAuth } from '@/lib/auth-context';
import { api } from '@/lib/api';
import { Button } from '@/components/ui/button';
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card';
import { cn } from '@/lib/utils';

export function DangerZoneCard() {
  const { logout } = useAuth();
  const [modalOpen, setModalOpen] = useState(false);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const handleDelete = async () => {
    setError(null);
    setLoading(true);
    try {
      await api.deleteAccount();
      logout();
      localStorage.removeItem('cacique_token');
      localStorage.removeItem('cacique_user');
      setModalOpen(false);
      window.location.href = '/';
    } catch (err) {
      const message = err instanceof Error ? err.message : 'Error al eliminar la cuenta';
      setError(message);
    } finally {
      setLoading(false);
    }
  };

  const modal = (
    <div
      className={cn(
        'fixed inset-0 z-50 flex items-center justify-center p-4',
        'bg-black/60 backdrop-blur-sm',
      )}
      onClick={() => setModalOpen(false)}
    >
      <div
        className="bg-slate-900 border border-red-500/30 rounded-xl p-6 shadow-2xl shadow-black/40 w-full max-w-md"
        onClick={(e) => e.stopPropagation()}
      >
        <div className="flex items-start gap-3 mb-4">
          <AlertCircle className="w-6 h-6 text-red-400 flex-shrink-0 mt-0.5" />
          <div>
            <h3 className="text-lg font-bold text-white">Eliminar cuenta</h3>
            <p className="text-sm text-slate-400 mt-1">
              Esta acción es irreversible y eliminará todos tus datos permanentemente.
            </p>
          </div>
        </div>
        {error && (
          <div className="p-3 bg-red-500/10 border border-red-500/30 rounded-lg text-red-400 text-sm mb-4" role="alert">
            {error}
          </div>
        )}
        <div className="mt-6 flex gap-3">
          <Button variant="outline" size="sm" onClick={() => setModalOpen(false)} className="flex-1">
            Cancelar
          </Button>
          <Button
            variant="danger"
            size="sm"
            onClick={handleDelete}
            isLoading={loading}
            disabled={loading}
            className="flex-1"
          >
            Eliminar cuenta
          </Button>
        </div>
      </div>
    </div>
  );

  return (
    <>
      <Card className={cn('border-red-500/20 bg-slate-900/50 p-6')}>
        <CardHeader className="flex flex-row items-center justify-between space-y-0 pb-2">
          <CardTitle className="flex items-center gap-2">
            <AlertCircle className="w-5 h-5 text-red-400" />
            Zona de peligro
          </CardTitle>
        </CardHeader>
        <CardContent className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3">
          <p className="text-sm text-slate-400">
            Esta acción es irreversible y eliminará todos tus datos permanentemente.
          </p>
          <Button
            variant="danger"
            size="sm"
            onClick={() => setModalOpen(true)}
            className="w-full sm:w-auto shrink-0 gap-2"
          >
            <Trash2 className="w-4 h-4" /> Eliminar cuenta
          </Button>
        </CardContent>
      </Card>
      {modalOpen && createPortal(modal, document.body)}
    </>
  );
}
