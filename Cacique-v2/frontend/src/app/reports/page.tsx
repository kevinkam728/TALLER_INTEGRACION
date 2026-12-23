'use client';

import { useState, useEffect } from 'react';
import { api } from '@/lib/api';
import type { OverviewReport, EloRankingReport, EloRankingItem, ProbabilityAccuracyReport } from '@/lib/types';
import { Card, CardHeader, CardTitle, CardContent } from '@/components/ui/card';
import { Badge } from '@/components/ui/badge';
import { ScrollArea } from '@/components/ui/scroll-area';
import { Skeleton } from '@/components/ui/skeleton';
import { Avatar } from '@/components/ui/avatar';
import { cn, formatElo } from '@/lib/utils';
import { 
  BarChart3, 
  Trophy, 
  Target, 
  TrendingUp, 
  Users, 
  Activity, 
  Award,
  Loader2 
} from 'lucide-react';

const STAT_CARDS = [
  { key: 'total_partidos', label: 'Total Partidos', icon: Activity, color: 'text-blue-400', bg: 'bg-blue-500/10' },
  { key: 'partidos_en_vivo', label: 'En Vivo', icon: Activity, color: 'text-emerald-400', bg: 'bg-emerald-500/10' },
  { key: 'partidos_finalizados', label: 'Finalizados', icon: Target, color: 'text-slate-400', bg: 'bg-slate-500/10' },
  { key: 'competiciones_activas', label: 'Competiciones', icon: Trophy, color: 'text-amber-400', bg: 'bg-amber-500/10' },
  { key: 'total_equipos', label: 'Equipos', icon: Users, color: 'text-purple-400', bg: 'bg-purple-500/10' },
  { key: 'total_usuarios', label: 'Usuarios', icon: Users, color: 'text-pink-400', bg: 'bg-pink-500/10' },
  { key: 'registros_historial', label: 'Historial', icon: BarChart3, color: 'text-indigo-400', bg: 'bg-indigo-500/10' },
] as const;

export default function ReportsPage() {
  const [overview, setOverview] = useState<OverviewReport | null>(null);
  const [eloRanking, setEloRanking] = useState<EloRankingReport | null>(null);
  const [probAccuracy, setProbAccuracy] = useState<ProbabilityAccuracyReport | null>(null);
  const [loading, setLoading] = useState(true);
  const [eloLoading, setEloLoading] = useState(true);
  const [probLoading, setProbLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    const fetchAll = async () => {
      try {
        setError(null);
        const [overviewData, eloData, probData] = await Promise.all([
          api.getOverviewReport(),
          api.getEloRanking(),
          api.getProbabilityAccuracy(),
        ]);
        setOverview(overviewData);
        setEloRanking(eloData);
        setProbAccuracy(probData);
      } catch (err) {
        setError(err instanceof Error ? err.message : 'Error al cargar reportes');
      } finally {
        setLoading(false);
        setEloLoading(false);
        setProbLoading(false);
      }
    };
    fetchAll();
  }, []);

  if (loading) {
    return (
      <div className="space-y-6">
        <div>
          <h1 className="text-2xl font-bold text-white">Reportes & Elo</h1>
          <p className="text-slate-400 mt-1">Análisis estadístico y rankings de rendimiento</p>
        </div>
        <div className="grid gap-4 md:grid-cols-2 lg:grid-cols-4">
          {STAT_CARDS.map((stat, i) => (
            <Card key={i} className="bg-stadium">
              <CardContent className="pt-6">
                <div className="flex items-center justify-between">
                  <div>
                    <Skeleton className="h-4 w-24 mb-2" />
                    <Skeleton className="h-8 w-16" />
                  </div>
                  <Skeleton variant="circular" className="w-12 h-12" />
                </div>
              </CardContent>
            </Card>
          ))}
        </div>
      </div>
    );
  }

  return (
    <div className="space-y-6">
      {/* Header */}
      <div>
        <h1 className="text-2xl font-bold text-white">Reportes & Elo</h1>
        <p className="text-slate-400 mt-1">Análisis estadístico y rankings de rendimiento</p>
      </div>

      {/* Overview Stats */}
      <div className="grid gap-4 md:grid-cols-2 lg:grid-cols-4">
        {STAT_CARDS.map((stat) => (
          <Card key={stat.key} className="bg-stadium">
            <CardContent className="pt-4">
              <div className="flex items-center justify-between">
                <div>
                  <p className="text-sm text-slate-400">{stat.label}</p>
                  <p className="text-3xl font-bold text-white tabular-nums mt-1">
                    {overview ? overview[stat.key as keyof OverviewReport] : 0}
                  </p>
                </div>
                <div className={cn('w-12 h-12 rounded-xl flex items-center justify-center', stat.bg)}>
                  <stat.icon className={cn('w-6 h-6', stat.color)} />
                </div>
              </div>
            </CardContent>
          </Card>
        ))}
      </div>

      {/* Elo Ranking & Probability Accuracy */}
      <div className="grid gap-6 lg:grid-cols-2">
        {/* Elo Ranking */}
        <Card className="glass">
          <CardHeader className="flex flex-row items-center justify-between">
            <CardTitle className="flex items-center gap-2">
              <Award className="w-5 h-5 text-amber-400" />
              Ranking Elo
            </CardTitle>
            {eloLoading && <Loader2 className="w-5 h-5 animate-spin text-slate-400" />}
          </CardHeader>
          <CardContent className="p-0">
            {eloLoading ? (
              <div className="p-6">
                {[...Array(5)].map((_, i) => (
                  <div key={i} className="flex items-center gap-4 px-6 py-4 border-b border-slate-800/50">
                    <Skeleton className="h-6 w-8" />
                    <Skeleton className="h-5 w-32" />
                    <Skeleton className="h-4 w-16" />
                    <Skeleton className="h-4 w-16" />
                  </div>
                ))}
              </div>
            ) : eloRanking ? (
              <ScrollArea className="max-h-[500px]">
                <table className="w-full">
                  <thead>
                    <tr className="bg-slate-900/50 border-b border-slate-800">
                      <th className="px-6 py-3 text-left text-xs font-semibold text-slate-400 uppercase tracking-wider w-12">#</th>
                      <th className="px-6 py-3 text-left text-xs font-semibold text-slate-400 uppercase tracking-wider">Equipo</th>
                      <th className="px-6 py-3 text-right text-xs font-semibold text-slate-400 uppercase tracking-wider w-24">Elo</th>
                      <th className="px-6 py-3 text-right text-xs font-semibold text-slate-400 uppercase tracking-wider w-20">Pts</th>
                      <th className="px-6 py-3 text-right text-xs font-semibold text-slate-400 uppercase tracking-wider w-20">Dif. Gol</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-800/50">
                    {eloRanking.ranking.map((team, index) => (
                      <tr key={`${team.equipo_id}-${index}`} className={cn(
                        'hover:bg-slate-800/50 transition-colors',
                        index === 0 && 'bg-amber-500/5',
                        index === 1 && 'bg-amber-500/3',
                        index === 2 && 'bg-amber-500/2'
                      )}>
                        <td className="px-6 py-3">
                          <span className={cn(
                            'font-bold tabular-nums',
                            index === 0 && 'text-amber-400 text-lg',
                            index === 1 && 'text-amber-300',
                            index === 2 && 'text-amber-200'
                          )}>
                            {team.posicion}
                          </span>
                        </td>
                        <td className="px-6 py-3">
                          <div className="flex items-center gap-3">
                            <Avatar src={team.equipo_escudo} fallback={team.equipo_nombre.slice(0, 3).toUpperCase()} size="sm" />
                            <span className="font-medium text-white">{team.equipo_nombre}</span>
                          </div>
                        </td>
                        <td className="px-6 py-3 text-right font-mono tabular-nums text-white">
                          {formatElo(team.elo_rating)}
                        </td>
                        <td className="px-6 py-3 text-right text-slate-300 tabular-nums">{team.puntos}</td>
                        <td className="px-6 py-3 text-right font-mono tabular-nums">
                          <span className={cn('font-semibold', team.diferencia_gol > 0 && 'text-emerald-400', team.diferencia_gol < 0 && 'text-red-400')}>
                            {team.diferencia_gol > 0 ? '+' : ''}{team.diferencia_gol}
                          </span>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </ScrollArea>
            ) : (
              <div className="p-12 text-center text-slate-400">No hay datos de ranking Elo disponibles</div>
            )}
          </CardContent>
        </Card>

        {/* Probability Accuracy */}
        <Card className="glass">
          <CardHeader className="flex flex-row items-center justify-between">
            <CardTitle className="flex items-center gap-2">
              <Target className="w-5 h-5 text-emerald-400" />
              Precisión de Probabilidades
            </CardTitle>
            {probLoading && <Loader2 className="w-5 h-5 animate-spin text-slate-400" />}
          </CardHeader>
          <CardContent>
            {probLoading ? (
              <div className="space-y-4">
                {[...Array(3)].map((_, i) => (
                  <div key={i} className="flex items-center justify-between p-4 bg-slate-800/50 rounded-lg">
                    <Skeleton className="h-5 w-32" />
                    <Skeleton className="h-8 w-20" />
                  </div>
                ))}
              </div>
            ) : probAccuracy ? (
              <div className="space-y-6">
                {/* Main Metrics */}
                <div className="grid gap-4 grid-cols-2 md:grid-cols-4">
                  <MetricCard 
                    label="Total Partidos" 
                    value={probAccuracy.total_partidos} 
                    icon={Activity} 
                    color="blue" 
                  />
                  <MetricCard 
                    label="Aciertos" 
                    value={probAccuracy.aciertos} 
                    icon={Target} 
                    color="emerald" 
                  />
                  <MetricCard 
                    label="Precisión" 
                    value={`${(probAccuracy.precision * 100).toFixed(1)}%`} 
                    icon={TrendingUp} 
                    color="amber" 
                  />
                  <MetricCard 
                    label="Brier Score" 
                    value={probAccuracy.brier_score_promedio.toFixed(4)} 
                    icon={BarChart3} 
                    color="purple" 
                  />
                </div>

                {/* Details by Match */}
                {probAccuracy.detalles.length > 0 && (
                  <div>
                    <h4 className="text-sm font-medium text-slate-300 mb-3">Detalle por Partido</h4>
                    <ScrollArea className="max-h-96">
                      <table className="w-full">
                        <thead>
                          <tr className="bg-slate-900/50 border-b border-slate-800">
                            <th className="px-4 py-2 text-left text-xs font-semibold text-slate-400 uppercase tracking-wider">Partido</th>
                            <th className="px-4 py-2 text-center text-xs font-semibold text-slate-400 uppercase tracking-wider">Resultado</th>
                            <th className="px-4 py-2 text-center text-xs font-semibold text-slate-400 uppercase tracking-wider">Prob Local</th>
                            <th className="px-4 py-2 text-center text-xs font-semibold text-slate-400 uppercase tracking-wider">Prob Empate</th>
                            <th className="px-4 py-2 text-center text-xs font-semibold text-slate-400 uppercase tracking-wider">Prob Visitante</th>
                            <th className="px-4 py-2 text-center text-xs font-semibold text-slate-400 uppercase tracking-wider">Acierto</th>
                            <th className="px-4 py-2 text-center text-xs font-semibold text-slate-400 uppercase tracking-wider">Brier</th>
                          </tr>
                        </thead>
                        <tbody className="divide-y divide-slate-800/50">
                          {probAccuracy.detalles.map((detail, i) => (
                            <tr key={`${detail.id_partido}-${i}`} className="hover:bg-slate-800/50">
                              <td className="px-4 py-2 text-slate-300">{detail.local} vs {detail.visitante}</td>
                              <td className="px-4 py-2 text-center font-medium">
                                <span className={cn(
                                  detail.resultado_real === 'local' && 'text-emerald-400',
                                  detail.resultado_real === 'empate' && 'text-amber-400',
                                  detail.resultado_real === 'visitante' && 'text-blue-400'
                                )}>
                                  {detail.resultado_real}
                                </span>
                              </td>
                              <td className="px-4 py-2 text-center font-mono text-emerald-400">{(detail.prob_local * 100).toFixed(1)}%</td>
                              <td className="px-4 py-2 text-center font-mono text-amber-400">{(detail.prob_empate * 100).toFixed(1)}%</td>
                              <td className="px-4 py-2 text-center font-mono text-blue-400">{(detail.prob_visitante * 100).toFixed(1)}%</td>
                              <td className="px-4 py-2 text-center">
                                {detail.acierto ? (
                                  <span className="text-emerald-400">✓</span>
                                ) : (
                                  <span className="text-red-400">✗</span>
                                )}
                              </td>
                              <td className="px-4 py-2 text-center font-mono text-slate-300">{detail.brier_score.toFixed(4)}</td>
                            </tr>
                          ))}
                        </tbody>
                      </table>
                    </ScrollArea>
                  </div>
                )}
              </div>
            ) : (
              <div className="p-12 text-center text-slate-400">No hay datos de precisión disponibles</div>
            )}
          </CardContent>
        </Card>
      </div>
    </div>
  );
}

function MetricCard({ label, value, icon: Icon, color }: { label: string; value: string | number; icon: React.ComponentType<{ className?: string }>; color: string }) {
  const colors = {
    blue: 'text-blue-400 bg-blue-500/10',
    emerald: 'text-emerald-400 bg-emerald-500/10',
    amber: 'text-amber-400 bg-amber-500/10',
    purple: 'text-purple-400 bg-purple-500/10',
    red: 'text-red-400 bg-red-500/10',
  };

  return (
    <div className="p-4 bg-slate-800/50 border border-slate-700 rounded-xl">
      <div className="flex items-center justify-between mb-2">
        <span className="text-xs text-slate-400">{label}</span>
        <div className={cn('w-8 h-8 rounded-lg flex items-center justify-center', colors[color as keyof typeof colors] || colors.blue)}>
          <Icon className="w-4 h-4" />
        </div>
      </div>
      <p className="text-2xl font-bold text-white tabular-nums">{value}</p>
    </div>
  );
}