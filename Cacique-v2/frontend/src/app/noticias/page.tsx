'use client';

import { useState, useEffect, useRef } from 'react';
import { api } from '@/lib/api';
import type { NewsItem, LigaDisponible } from '@/lib/types';
import { Card, CardContent, CardFooter } from '@/components/ui/card';
import { Button } from '@/components/ui/button';
import { Select } from '@/components/ui/select';
import { Skeleton } from '@/components/ui/skeleton';
import {
  RotateCcw,
  ChevronLeft,
  ChevronRight,
  ExternalLink,
  Newspaper,
  Clock,
  Search,
  X,
  ChevronDown,
} from 'lucide-react';
import { formatRelativeTime, truncate, cn } from '@/lib/utils';

const PAGE_SIZE = 20;

function formatRelativeShort(dateString: string): string {
  return formatRelativeTime(dateString).replace(/\balrededor de\s+/i, '');
}

interface NewsCardProps {
  noticia: NewsItem;
}

function NewsCard({ noticia }: NewsCardProps) {
  const hasImage = Boolean(noticia.imagen_url);
  const [imageError, setImageError] = useState(false);
  const showImage = hasImage && !imageError;

  const handleClick = (e: React.MouseEvent) => {
    // Si el clic proviene del botón de enlace, dejar que el navegador lo maneje.
    if ((e.target as HTMLElement).closest('[data-link-button]')) return;
    window.open(noticia.url, '_blank', 'noopener,noreferrer');
  };

  return (
    <Card
      className="glass-strong hover:bg-slate-800/60 transition-all duration-200 cursor-pointer group flex flex-col h-full"
      onClick={handleClick}
    >
      <div className="relative overflow-hidden rounded-lg aspect-video bg-slate-900 shrink-0">
        {showImage ? (
          <img
            src={showImage ? noticia.imagen_url! : undefined}
            alt={noticia.titulo}
            className="w-full h-full object-cover object-top group-hover:scale-105 transition-transform duration-300"
            loading="lazy"
            onError={() => setImageError(true)}
          />
        ) : null}
        {!showImage && (
          <div className="w-full h-full flex items-center justify-center bg-slate-800/50">
            <Newspaper className="w-10 h-10 text-slate-600" />
          </div>
        )}
        {noticia.idioma && noticia.idioma !== 'es' && (
          <span className="absolute top-2 left-2 z-10 flex items-center gap-1 px-2 py-0.5 rounded-full bg-slate-900/90 border border-slate-700 text-[10px] font-bold text-slate-200 uppercase tracking-tighter">
            {noticia.idioma.toUpperCase()}
          </span>
        )}
        <span className="absolute top-2 right-2 z-10 flex items-center gap-1 px-2 py-0.5 rounded-full bg-slate-900/90 border border-slate-700 text-[10px] font-bold text-emerald-400 uppercase tracking-tighter">
          {noticia.liga_nombre}
        </span>
      </div>

      <CardContent className="pt-4 pb-2 flex-1">
        <h3 className="font-semibold text-white leading-snug line-clamp-2 group-hover:text-emerald-400 transition-colors">
          {noticia.titulo}
        </h3>
        {noticia.resumen && (
          <p className="mt-2 text-sm text-slate-400 line-clamp-3">{truncate(noticia.resumen, 220)}</p>
        )}
      </CardContent>

      <CardFooter className="pt-3 pb-3 mt-auto">
        <div className="flex items-center justify-between gap-2 w-full">
          <div className="flex items-center gap-1.5 text-xs text-slate-500">
            <Clock className="w-3 h-3" />
            <span>{formatRelativeShort(noticia.fecha_publicacion)}</span>
          </div>
          <div data-link-button>
            <a
              href={noticia.url}
              target="_blank"
              rel="noopener noreferrer"
              className="flex items-center gap-1 text-xs font-medium text-emerald-400 hover:text-emerald-300 transition-colors"
            >
              Leer en ESPN <ExternalLink className="w-3 h-3" />
            </a>
          </div>
        </div>
      </CardFooter>
    </Card>
  );
}

export default function NoticiasPage() {
  const [noticias, setNoticias] = useState<NewsItem[]>([]);
  const [total, setTotal] = useState(0);
  const [limit] = useState(PAGE_SIZE);
  const [offset, setOffset] = useState(0);
  const [ligasDisponibles, setLigasDisponibles] = useState<LigaDisponible[]>([]);
  const [actualizadoAt, setActualizadoAt] = useState<string | null>(null);
  const [ligaSeleccionada, setLigaSeleccionada] = useState('');
  const [searchInput, setSearchInput] = useState('');
  const [debouncedQuery, setDebouncedQuery] = useState('');
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const fetchRef = useRef(0);

  // Debounce del input de búsqueda: 500ms, con cleanup en cada cambio de searchInput.
  // Al actualizar debouncedQuery se resetea el offset a la primera página.
  useEffect(() => {
    const timer = setTimeout(() => {
      setDebouncedQuery(searchInput);
      setOffset(0);
    }, 500);
    return () => clearTimeout(timer);
  }, [searchInput]);

  // Único effect de carga, con flag cancelled para ignorar respuestas viejas.
  useEffect(() => {
    let cancelled = false;
    let requestId: number | null = null;

    const load = async () => {
      requestId = ++fetchRef.current;
      setError(null);
      try {
        setLoading(true);
        const params: { liga?: string; q?: string; limit: number; offset: number } = {
          limit,
          offset,
        };
        if (ligaSeleccionada) params.liga = ligaSeleccionada;
        if (debouncedQuery) params.q = debouncedQuery;

        const data = await api.getNews(params);
        if (cancelled) return;
        if (requestId !== null && requestId !== fetchRef.current) return;

        setNoticias(data.noticias);
        setTotal(data.total);
        setLigasDisponibles(data.ligas_disponibles);
        setActualizadoAt(data.actualizado_at);
      } catch (err) {
        if (cancelled) return;
        if (requestId !== null && requestId !== fetchRef.current) return;
        setError(err instanceof Error ? err.message : 'Error al cargar noticias');
      } finally {
        if (!cancelled && (requestId === null || requestId === fetchRef.current)) {
          setLoading(false);
        }
      }
    };

    void load();

    return () => {
      cancelled = true;
    };
  }, [ligaSeleccionada, debouncedQuery, offset, limit]);

  const hasPrevious = offset > 0;
  const hasNext = offset + limit < total;

  const handlePrevious = async () => {
    if (!hasPrevious) return;
    setOffset((prev) => Math.max(0, prev - limit));
  };

  const handleNext = async () => {
    if (!hasNext) return;
    setOffset((prev) => prev + limit);
  };

  const handleSearchChange = (value: string) => {
    setSearchInput(value);
    if (!value) {
      setDebouncedQuery('');
    }
  };

  const handleSearchSubmit = (e: React.KeyboardEvent<HTMLInputElement>) => {
    if (e.key === 'Enter') {
      e.preventDefault();
      setDebouncedQuery(searchInput);
      setOffset(0);
    }
  };

  const handleClearSearch = () => {
    setSearchInput('');
    setDebouncedQuery('');
    setOffset(0);
  };

  const handleLigaChange = (value: string) => {
    setLigaSeleccionada(value);
    setOffset(0);
  };

  const handleRefresh = () => {
    setOffset(0);
  };

  const filtroActivo = Boolean(ligaSeleccionada) || Boolean(debouncedQuery.trim());

  const tieneFiltros = Boolean(ligaSeleccionada) || Boolean(searchInput.trim());

  const pluralNoticias = total === 1 ? '1 noticia' : `${total} noticias`;

  if (error) {
    return (
      <div className="space-y-6">
        <div className="flex items-center justify-between">
          <div>
            <h1 className="text-2xl font-bold text-white">Noticias</h1>
            <p className="text-slate-400 mt-1">Últimas noticias de fútbol de ESPN</p>
          </div>
          <Button variant="outline" size="sm" onClick={handleRefresh}>
            <RotateCcw className="w-4 h-4" />
          </Button>
        </div>
        <Card className="glass text-center py-12 border-red-500/20">
          <CardContent>
            <p className="text-red-400 text-sm font-medium">{error}</p>
            <Button
              variant="outline"
              size="sm"
              onClick={handleRefresh}
              className="mt-4 gap-2"
            >
              <RotateCcw className="w-4 h-4" />
              Reintentar
            </Button>
          </CardContent>
        </Card>
      </div>
    );
  }

  return (
    <div className="space-y-6">
      {/* Header */}
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold text-white">Noticias</h1>
          <p className="text-slate-400 mt-1">
            Últimas noticias de fútbol de ESPN por liga y competición.
            {actualizadoAt && (
              <span className="text-slate-300">
                {' · '}Actualizado {formatRelativeShort(actualizadoAt)}
              </span>
            )}
          </p>
        </div>
        <div className="flex items-center gap-3">
          <Button variant="outline" size="sm" onClick={handleRefresh} className="gap-2">
            <RotateCcw className="w-4 h-4" />
            Actualizar
          </Button>
        </div>
      </div>

      {/* Filtros */}
      <Card className="glass">
        <CardContent className="px-6 py-4">
          <div className="flex flex-col md:flex-row md:items-end gap-4">
            <div className="w-full md:w-64 shrink-0">
              <label className="block text-xs font-medium text-slate-300 mb-1.5 uppercase tracking-wider">
                Liga
              </label>
              <div className="relative">
                <Select
                  options={[
                    { value: '', label: 'Todas las ligas' },
                    ...deduplicarLigas(ligasDisponibles).map((liga) => ({
                      value: liga.slug,
                      label: liga.nombre,
                    })),
                  ]}
                  value={ligaSeleccionada}
                  onChange={(e: React.ChangeEvent<HTMLSelectElement>) =>
                    handleLigaChange(e.target.value)
                  }
                  placeholder="Todas las ligas"
                  className="w-full h-10 appearance-none pr-9 rounded-md border-slate-700 bg-slate-900/50 text-sm"
                  style={{ backgroundImage: 'none' }}
                />
                <ChevronDown
                  className="pointer-events-none absolute right-3 top-1/2 -translate-y-1/2 w-4 h-4 text-slate-500"
                  aria-hidden="true"
                />
              </div>
            </div>
            <div className="w-full flex-1 min-w-0">
              <label className="block text-xs font-medium text-slate-300 mb-1.5 uppercase tracking-wider">
                Buscar
              </label>
              <div
                className={cn(
                  'flex items-center gap-2 rounded-md border px-3 h-10 bg-slate-900/50 text-white',
                  'focus-within:ring-2 focus-within:ring-emerald-500/50 focus-within:border-emerald-500',
                  loading ? 'border-slate-700 opacity-60' : 'border-slate-700'
                )}
              >
                <Search className="shrink-0 w-4 h-4 text-slate-500" aria-hidden="true" />
                <input
                  type="text"
                  value={searchInput}
                  onChange={(e) => handleSearchChange(e.target.value)}
                  onKeyDown={handleSearchSubmit}
                  placeholder="Buscar por equipo, jugador o titular..."
                  className="flex-1 min-w-0 bg-transparent outline-none text-sm placeholder:text-slate-500"
                />
                {searchInput.trim() !== '' && (
                  <button
                    type="button"
                    onClick={handleClearSearch}
                    className="shrink-0 p-1 text-slate-500 hover:text-white hover:bg-slate-800 rounded"
                    aria-label="Limpiar búsqueda"
                  >
                    <X className="w-4 h-4" />
                  </button>
                )}
              </div>
            </div>
          </div>

          <div className="mt-3 flex items-center justify-between gap-3">
            <span className="text-xs text-slate-400">
              {loading ? 'Buscando...' : pluralNoticias}
              {loading && (
                <RotateCcw className="w-3 h-3 animate-spin inline-block ml-1" />
              )}
            </span>
            {tieneFiltros && (
              <Button
                variant="outline"
                size="sm"
                onClick={() => {
                  setLigaSeleccionada('');
                  setSearchInput('');
                  setDebouncedQuery('');
                  setOffset(0);
                }}
                className="gap-2"
              >
                Limpiar filtros
              </Button>
            )}
          </div>
        </CardContent>
      </Card>

      {/* Resultados */}
      {loading ? (
        <div className="grid gap-4 md:grid-cols-2 lg:grid-cols-3 opacity-60">
          {[...Array(6)].map((_, i) => (
            <Card key={`skeleton-news-${i}`} className="bg-stadium">
              <CardContent className="pt-6">
                <div className="relative overflow-hidden rounded-lg aspect-video bg-slate-900 mb-4">
                  <Skeleton className="h-full w-full" />
                </div>
                <Skeleton className="h-5 w-3/4 mb-3" />
                <Skeleton className="h-3 w-full mb-2" />
                <Skeleton className="h-3 w-1/2" />
                <div className="flex items-center gap-1.5 mt-4">
                  <Skeleton className="h-3 w-20" />
                  <Skeleton className="h-3 w-16" />
                </div>
              </CardContent>
            </Card>
          ))}
        </div>
      ) : noticias.length === 0 && !error ? (
        <Card className="glass text-center py-12">
          <CardContent>
            <p className="text-slate-400">
              No se encontraron noticias{filtroActivo ? ' con estos filtros' : ''}.
            </p>
            {filtroActivo && (
              <Button
                variant="outline"
                size="sm"
                onClick={() => {
                  setLigaSeleccionada('');
                  setSearchInput('');
                  setDebouncedQuery('');
                  setOffset(0);
                }}
                className="mt-4 gap-2"
              >
                Limpiar filtros
              </Button>
            )}
          </CardContent>
        </Card>
      ) : (
        <div className="grid gap-4 md:grid-cols-2 lg:grid-cols-3">
          {noticias.map((noticia) => (
            <NewsCard key={noticia.id} noticia={noticia} />
          ))}
        </div>
      )}

      {/* Paginación */}
      {total > 0 && (hasPrevious || hasNext) && (
        <div className="flex items-center justify-between gap-4">
          <Button
            variant="outline"
            size="sm"
            disabled={!hasPrevious}
            onClick={handlePrevious}
            className="gap-2"
          >
            <ChevronLeft className="w-4 h-4" />
            Anterior
          </Button>
          <div className="flex items-center gap-1 text-xs text-slate-400">
            <span>Mostrando {offset + 1} a </span>
            <span className="text-white font-medium">{Math.min(offset + limit, total)}</span>
            <span> de {total}</span>
          </div>
          <Button
            variant="outline"
            size="sm"
            disabled={!hasNext}
            onClick={handleNext}
            className="gap-2"
          >
            Siguiente
            <ChevronRight className="w-4 h-4" />
          </Button>
        </div>
      )}
    </div>
  );

  function deduplicarLigas(ligas: LigaDisponible[]): LigaDisponible[] {
    const vistos = new Set<string>();
    const resultado: LigaDisponible[] = [];
    for (const liga of ligas) {
      if (!liga.slug || liga.slug === 'all') continue;
      if (vistos.has(liga.slug)) continue;
      vistos.add(liga.slug);
      resultado.push(liga);
    }
    return resultado;
  }
}
