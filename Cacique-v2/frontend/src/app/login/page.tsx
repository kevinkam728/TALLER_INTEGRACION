'use client';

import { useState, Suspense, useEffect } from 'react';
import { useRouter, useSearchParams } from 'next/navigation';
import Link from 'next/link';
import { useAuth } from '@/lib/auth-context';
import { Input } from '@/components/ui/input';
import { Button } from '@/components/ui/button';
import { Card, CardHeader, CardTitle, CardDescription, CardContent, CardFooter } from '@/components/ui/card';
import { TabsProvider, TabsList, TabTrigger, TabContent } from '@/components/ui/tabs';
import { cn } from '@/lib/utils';
import { Trophy, Mail, Lock, User, Eye, EyeOff, Loader2 } from 'lucide-react';
import { Skeleton } from '@/components/ui/skeleton';

function isValidNext(next: string | null): string | null {
  if (!next) return null;
  // Debe empezar con exactamente un '/' y no ser protocolo externo ni '//'
  if (!next.startsWith('/') || next.startsWith('//')) return null;
  if (next.includes('://')) return null;
  return next;
}

function LoginForm() {
  const router = useRouter();
  const searchParams = useSearchParams();
  const { login, register, isLoading: authLoading } = useAuth();
  const nextParam = searchParams.get('next');
  const next = isValidNext(nextParam);
  const [activeTab, setActiveTab] = useState(searchParams.get('tab') === 'register' ? 'register' : 'login');
  const [isLoading, setIsLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  
  // Redirect to a safe default if 'next' is invalid
  useEffect(() => {
    if (nextParam !== null && nextParam !== undefined && next === null) {
      router.replace('/');
    }
  }, [nextParam, next, router]);

  // Login form
  const [loginForm, setLoginForm] = useState({ username_or_email: '', contrasena: '' });
  const [showLoginPassword, setShowLoginPassword] = useState(false);
  
  // Register form
  const [registerForm, setRegisterForm] = useState({ correo: '', nombre_usuario: '', contrasena: '', confirmar_contrasena: '' });
  const [showRegisterPassword, setShowRegisterPassword] = useState(false);
  const [showConfirmPassword, setShowConfirmPassword] = useState(false);

  const handleLogin = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    setIsLoading(true);
    try {
      await login(loginForm.username_or_email, loginForm.contrasena);
      router.push(next || '/');
      router.refresh();
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Error al iniciar sesión');
    } finally {
      setIsLoading(false);
    }
  };

  const handleRegister = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    
    if (registerForm.contrasena !== registerForm.confirmar_contrasena) {
      setError('Las contraseñas no coinciden');
      return;
    }
    
    if (registerForm.contrasena.length < 8) {
      setError('La contraseña debe tener al menos 8 caracteres');
      return;
    }

    setIsLoading(true);
    try {
      await register(registerForm.correo, registerForm.nombre_usuario, registerForm.contrasena);
      router.push(next || '/');
      router.refresh();
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Error al crear cuenta');
    } finally {
      setIsLoading(false);
    }
  };

  return (
    <div className="min-h-screen flex items-center justify-center p-6 bg-stadium">
      <div className="w-full max-w-md">
        {/* Brand */}
        <div className="text-center mb-8">
          <Link href="/" className="inline-flex items-center gap-3 mb-4">
            <div className="w-12 h-12 rounded-xl bg-gradient-to-br from-emerald-500 to-blue-600 flex items-center justify-center">
              <Trophy className="w-7 h-7 text-white" />
            </div>
            <span className="font-bold text-white text-2xl tracking-tight">Cacique</span>
          </Link>
          <p className="text-slate-400">Night Stadium Analytics</p>
        </div>

        <Card className="glass">
          <CardHeader className="text-center pb-2">
            <CardTitle className="text-xl">{activeTab === 'login' ? 'Iniciar Sesión' : 'Crear Cuenta'}</CardTitle>
            <CardDescription>
              {activeTab === 'login' 
                ? 'Accede a tu cuenta para favoritos y alertas' 
                : 'Únete para personalizar tu experiencia'}
            </CardDescription>
          </CardHeader>

          <TabsProvider value={activeTab} onValueChange={setActiveTab}>
            <TabsList className="bg-slate-800/50" aria-label="Autenticación">
              <TabTrigger value="login">Iniciar Sesión</TabTrigger>
              <TabTrigger value="register">Crear Cuenta</TabTrigger>
            </TabsList>

            {error && (
              <div className="mb-4 p-3 bg-red-500/10 border border-red-500/30 rounded-lg text-red-400 text-sm" role="alert">
                {error}
              </div>
            )}

            {/* Login Form */}
            <TabContent value="login">
              <form onSubmit={handleLogin} className="space-y-4 mt-4">
                <Input
                  label="Usuario o Email"
                  type="text"
                  placeholder="usuario@ejemplo.com"
                  value={loginForm.username_or_email}
                  onChange={(e) => setLoginForm({ ...loginForm, username_or_email: e.target.value })}
                  required
                  autoComplete="username"
                  disabled={isLoading || authLoading}
                />
                <div className="relative">
                  <Input
                    label="Contraseña"
                    type={showLoginPassword ? 'text' : 'password'}
                    placeholder="••••••••"
                    value={loginForm.contrasena}
                    onChange={(e) => setLoginForm({ ...loginForm, contrasena: e.target.value })}
                    required
                    autoComplete="current-password"
                    disabled={isLoading || authLoading}
                  />
                  <button
                    type="button"
                    onClick={() => setShowLoginPassword(!showLoginPassword)}
                    className="absolute right-3 top-[38px] text-slate-500 hover:text-white transition-colors"
                    aria-label={showLoginPassword ? 'Ocultar contraseña' : 'Mostrar contraseña'}
                  >
                    {showLoginPassword ? <EyeOff className="w-5 h-5" /> : <Eye className="w-5 h-5" />}
                  </button>
                </div>
                <Button type="submit" className="w-full" isLoading={isLoading || authLoading} size="lg">
                  {isLoading || authLoading ? (
                    <>
                      <Loader2 className="w-5 h-5 animate-spin" />
                      Iniciando...
                    </>
                  ) : (
                    'Iniciar Sesión'
                  )}
                </Button>
              </form>
            </TabContent>

            {/* Register Form */}
            <TabContent value="register">
              <form onSubmit={handleRegister} className="space-y-4 mt-4">
                <Input
                  label="Correo Electrónico"
                  type="email"
                  placeholder="usuario@ejemplo.com"
                  value={registerForm.correo}
                  onChange={(e) => setRegisterForm({ ...registerForm, correo: e.target.value })}
                  required
                  autoComplete="email"
                  disabled={isLoading || authLoading}
                />
                <Input
                  label="Nombre de Usuario"
                  type="text"
                  placeholder="miusuario"
                  value={registerForm.nombre_usuario}
                  onChange={(e) => setRegisterForm({ ...registerForm, nombre_usuario: e.target.value })}
                  required
                  minLength={3}
                  maxLength={30}
                  autoComplete="username"
                  disabled={isLoading || authLoading}
                />
                <div className="relative">
                  <Input
                    label="Contraseña"
                    type={showRegisterPassword ? 'text' : 'password'}
                    placeholder="••••••••"
                    value={registerForm.contrasena}
                    onChange={(e) => setRegisterForm({ ...registerForm, contrasena: e.target.value })}
                    required
                    minLength={8}
                    autoComplete="new-password"
                    disabled={isLoading || authLoading}
                  />
                  <button
                    type="button"
                    onClick={() => setShowRegisterPassword(!showRegisterPassword)}
                    className="absolute right-3 top-[38px] text-slate-500 hover:text-white transition-colors"
                    aria-label={showRegisterPassword ? 'Ocultar contraseña' : 'Mostrar contraseña'}
                  >
                    {showRegisterPassword ? <EyeOff className="w-5 h-5" /> : <Eye className="w-5 h-5" />}
                  </button>
                </div>
                <div className="relative">
                  <Input
                    label="Confirmar Contraseña"
                    type={showConfirmPassword ? 'text' : 'password'}
                    placeholder="••••••••"
                    value={registerForm.confirmar_contrasena}
                    onChange={(e) => setRegisterForm({ ...registerForm, confirmar_contrasena: e.target.value })}
                    required
                    autoComplete="new-password"
                    disabled={isLoading || authLoading}
                    error={registerForm.contrasena && registerForm.confirmar_contrasena && registerForm.contrasena !== registerForm.confirmar_contrasena ? 'Las contraseñas no coinciden' : undefined}
                  />
                  <button
                    type="button"
                    onClick={() => setShowConfirmPassword(!showConfirmPassword)}
                    className="absolute right-3 top-[38px] text-slate-500 hover:text-white transition-colors"
                    aria-label={showConfirmPassword ? 'Ocultar contraseña' : 'Mostrar contraseña'}
                  >
                    {showConfirmPassword ? <EyeOff className="w-5 h-5" /> : <Eye className="w-5 h-5" />}
                  </button>
                </div>
                <Button type="submit" className="w-full" isLoading={isLoading || authLoading} size="lg">
                  {isLoading || authLoading ? (
                    <>
                      <Loader2 className="w-5 h-5 animate-spin" />
                      Creando cuenta...
                    </>
                  ) : (
                    'Crear Cuenta'
                  )}
                </Button>
              </form>
            </TabContent>
          </TabsProvider>

          <CardFooter className="justify-center pt-6">
            <p className="text-sm text-slate-400">
              {activeTab === 'login' ? '¿No tienes cuenta?' : '¿Ya tienes cuenta?'} 
              <button
                onClick={() => setActiveTab(activeTab === 'login' ? 'register' : 'login')}
                className="text-emerald-400 hover:text-emerald-300 font-medium ml-1"
              >
                {activeTab === 'login' ? 'Regístrate' : 'Inicia sesión'}
              </button>
            </p>
          </CardFooter>
        </Card>

        <p className="text-center text-xs text-slate-500 mt-6">
          Al continuar, aceptas los Términos de Servicio y la Política de Privacidad
        </p>
      </div>
    </div>
  );
}

export default function LoginPage() {
  return (
    <Suspense fallback={
      <div className="min-h-screen flex items-center justify-center p-6 bg-stadium">
        <div className="w-full max-w-md">
          <Card className="glass">
            <CardContent className="pt-6">
              <div className="space-y-4">
                <Skeleton className="h-8 w-48 mx-auto mb-4" />
                <Skeleton className="h-4 w-64 mx-auto" />
                <Skeleton className="h-48 w-full" />
              </div>
            </CardContent>
          </Card>
        </div>
      </div>
    }>
      <LoginForm />
    </Suspense>
  );
}