'use client';

import React, {
  createContext,
  useContext,
  useCallback,
  useEffect,
  useState,
  ReactNode,
} from 'react';
import { api } from '@/lib/api';
import type { FavoritesResponse } from '@/lib/types';

interface FavoritesContextType {
  favoriteCount: number;
  refreshFavoritesCount: () => Promise<void>;
  setFavoriteCount: (count: number) => void;
  adjustFavoriteCount: (delta: number) => void;
}

const FavoritesContext = createContext<FavoritesContextType | undefined>(undefined);

export function FavoritesProvider({ children }: { children: ReactNode }) {
  const [favoriteCount, setFavoriteCount] = useState(0);

  const refreshFavoritesCount = useCallback(async () => {
    try {
      const data: FavoritesResponse = await api.getFavorites();
      setFavoriteCount(data.total ?? data.equipos.length);
    } catch {
      // Silencioso: si no hay sesión (401) o falla la red, no rompemos el UI.
      setFavoriteCount(0);
    }
  }, []);

  useEffect(() => {
    // Solo consultar cuando hay sesión activa. Se re-ejecuta si el token cambia.
    refreshFavoritesCount();
  }, [refreshFavoritesCount]);

  const adjustFavoriteCount = useCallback((delta: number) => {
    setFavoriteCount((prev) => Math.max(0, prev + delta));
  }, []);

  return (
    <FavoritesContext.Provider
      value={{ favoriteCount, refreshFavoritesCount, setFavoriteCount, adjustFavoriteCount }}
    >
      {children}
    </FavoritesContext.Provider>
  );
}

export function useFavorites() {
  const context = useContext(FavoritesContext);
  if (context === undefined) {
    throw new Error('useFavorites must be used within a FavoritesProvider');
  }
  return context;
}
