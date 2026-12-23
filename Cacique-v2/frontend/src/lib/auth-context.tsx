'use client';

import React, {
  createContext,
  useContext,
  useState,
  useEffect,
  useCallback,
  ReactNode,
} from 'react';
import { api } from '@/lib/api';
import type { UserResponse, Token } from '@/lib/types';
import { useFavorites } from '@/lib/favorites-context';

interface AuthContextType {
  user: UserResponse | null;
  token: string | null;
  isLoading: boolean;
  isAuthenticated: boolean;
  login: (usernameOrEmail: string, password: string) => Promise<void>;
  register: (email: string, username: string, password: string) => Promise<void>;
  logout: () => void;
  refreshUser: () => Promise<void>;
  updateUser: (user: UserResponse) => void;
}

const AuthContext = createContext<AuthContextType | undefined>(undefined);

export function AuthProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<UserResponse | null>(null);
  const [token, setToken] = useState<string | null>(null);
  const [isLoading, setIsLoading] = useState(true);

  const { favoriteCount, refreshFavoritesCount, setFavoriteCount } = useFavorites();

  const refreshUser = useCallback(async () => {
    if (!token) {
      setIsLoading(false);
      return;
    }
    try {
      const response = await api.getMe();
      setUser(response.user);
    } catch (error) {
      console.error('Failed to refresh user:', error);
      logout();
    } finally {
      setIsLoading(false);
    }
  }, [token]);

  useEffect(() => {
    const storedToken = localStorage.getItem('cacique_token');
    const storedUser = localStorage.getItem('cacique_user');
    
    if (storedToken && storedUser) {
      setToken(storedToken);
      setUser(JSON.parse(storedUser));
      api.setToken(storedToken);
    }
    setIsLoading(false);
  }, []);

  const login = async (usernameOrEmail: string, password: string) => {
    const response = await api.login({ username_or_email: usernameOrEmail, contrasena: password });
    localStorage.setItem('cacique_token', response.access_token);
    localStorage.setItem('cacique_user', JSON.stringify(response.user));
    setToken(response.access_token);
    setUser(response.user);
    api.setToken(response.access_token);
    await refreshFavoritesCount();
  };

  const register = async (email: string, username: string, password: string) => {
    const response = await api.register({ correo: email, nombre_usuario: username, contrasena: password });
    localStorage.setItem('cacique_token', response.access_token);
    localStorage.setItem('cacique_user', JSON.stringify(response.user));
    setToken(response.access_token);
    setUser(response.user);
    api.setToken(response.access_token);
    await refreshFavoritesCount();
  };

  const logout = () => {
    localStorage.removeItem('cacique_token');
    localStorage.removeItem('cacique_user');
    setToken(null);
    setUser(null);
    api.setToken(null);
    setFavoriteCount(0);
  };

  const updateUser = useCallback((user: UserResponse) => {
    setUser(user);
    localStorage.setItem('cacique_user', JSON.stringify(user));
  }, []);

  return (
    <AuthContext.Provider value={{
      user,
      token,
      isLoading,
      isAuthenticated: !!token,
      login,
      register,
      logout,
      refreshUser,
      updateUser,
    }}>
      {children}
    </AuthContext.Provider>
  );
}

export function useAuth() {
  const context = useContext(AuthContext);
  if (context === undefined) {
    throw new Error('useAuth must be used within an AuthProvider');
  }
  return context;
}