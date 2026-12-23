'use client';

import { useState, useEffect, useRef, FormEvent } from 'react';
import { api } from '@/lib/api';
import { useWS } from '@/lib/ws-context';
import type { ChatMessage, ChatResponse, MatchBasicResponse } from '@/lib/types';
import { Card, CardHeader, CardTitle, CardContent } from '@/components/ui/card';
import { Input } from '@/components/ui/input';
import { Button } from '@/components/ui/button';
import { Badge } from '@/components/ui/badge';
import { ScrollArea } from '@/components/ui/scroll-area';
import { Avatar } from '@/components/ui/avatar';
import { Separator } from '@/components/ui/separator';
import { cn, getTeamsFromJuega } from '@/lib/utils';
import { 
  Bot, 
  Send, 
  Loader2, 
  Sparkles, 
  Database, 
  Zap, 
  Copy, 
  Check, 
  Trash2,
  MessageSquare,
  X 
} from 'lucide-react';

const QUICK_QUERIES = [
  '¿Cómo va el partido actual?',
  'Explica la probabilidad de local',
  '¿Qué jugadores están en forma?',
  'Análisis táctico del encuentro',
  'Historial entre estos equipos',
  'Pronóstico para el segundo tiempo',
];

function formatMatchLabel(match: MatchBasicResponse): string {
  const { local, visitante } = getTeamsFromJuega(match.juega);
  return `${local?.nombre ?? 'Local'} vs ${visitante?.nombre ?? 'Visitante'}`;
}

export default function ChatPage() {
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [input, setInput] = useState('');
  const [isLoading, setIsLoading] = useState(false);
  const [contextMatchId, setContextMatchId] = useState<number | null>(null);
  const [showQuickQueries, setShowQuickQueries] = useState(true);
  const [lastResponse, setLastResponse] = useState<ChatResponse | null>(null);
  const [liveMatches, setLiveMatches] = useState<MatchBasicResponse[]>([]);
  const [showMatchSelector, setShowMatchSelector] = useState(false);
  const messagesEndRef = useRef<HTMLDivElement>(null);
  const inputRef = useRef<HTMLInputElement>(null);
  const { matchConnected } = useWS();

  useEffect(() => {
    const fetchLiveMatches = async () => {
      try {
        const data = await api.getMatches({ estado: 'en_juego', limit: 20 });
        // Deduplicar por id_partido para evitar keys duplicadas en el selector.
        const uniqueById = new Map<number, MatchBasicResponse>();
        for (const match of data.partidos) {
          if (match?.id_partido != null) {
            uniqueById.set(match.id_partido, match);
          }
        }
        setLiveMatches(Array.from(uniqueById.values()));
      } catch (err) {
        console.error('Failed to fetch live matches:', err);
      }
    };

    void fetchLiveMatches();
  }, []);

  const scrollToBottom = () => {
    messagesEndRef.current?.scrollIntoView({ behavior: 'smooth' });
  };

  useEffect(() => {
    scrollToBottom();
  }, [messages]);

  const handleSend = async (e: FormEvent) => {
    e.preventDefault();
    if (!input.trim() || isLoading) return;

    const userMessage: ChatMessage = { role: 'user', content: input };
    setMessages(prev => [...prev, userMessage]);
    setShowQuickQueries(false);
    const currentInput = input;
    setInput('');
    setIsLoading(true);

    try {
      const response = await api.sendChatMessage({
        message: currentInput,
        id_partido: contextMatchId,
        history: messages,
      });

      setMessages(prev => [...prev, { role: 'assistant', content: response.reply }]);
      setLastResponse(response);
    } catch (error) {
      setMessages(prev => [...prev, { role: 'assistant', content: 'Error al conectar con el asistente. Inténtalo de nuevo.' }]);
    } finally {
      setIsLoading(false);
    }
  };

  const handleQuickQuery = (query: string) => {
    setInput(query);
    const currentInput = query;
    setInput('');
    setShowQuickQueries(false);
    setIsLoading(true);
    
    api.sendChatMessage({
      message: currentInput,
      id_partido: contextMatchId,
      history: messages,
    }).then(response => {
      setMessages(prev => [...prev, { role: 'user', content: currentInput }, { role: 'assistant', content: response.reply }]);
      setLastResponse(response);
    }).catch(() => {
      setMessages(prev => [...prev, { role: 'user', content: currentInput }, { role: 'assistant', content: 'Error al conectar con el asistente. Inténtalo de nuevo.' }]);
    }).finally(() => {
      setIsLoading(false);
    });
  };

  const copyToClipboard = (text: string) => {
    navigator.clipboard.writeText(text);
  };

  const clearChat = () => {
    setMessages([]);
    setLastResponse(null);
    setShowQuickQueries(true);
    setContextMatchId(null);
  };

  const contextMatch = contextMatchId != null
    ? liveMatches.find(m => m.id_partido === contextMatchId)
    : undefined;

  return (
    <div className="space-y-6 max-w-4xl mx-auto w-full">
      {/* Header */}
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold text-white flex items-center gap-3">
            <div className="w-10 h-10 rounded-lg bg-emerald-500/15 border border-emerald-500/30 text-emerald-400 flex items-center justify-center">
              <Bot className="w-5 h-5" />
            </div>
            Asistente Cacique
          </h1>
          <p className="text-slate-400 mt-1">Análisis contextual con IA y base de datos</p>
        </div>
        <div className="flex items-center gap-3">
          <Button variant="outline" size="sm" onClick={clearChat} disabled={messages.length === 0} className="gap-2">
            <Trash2 className="w-4 h-4" />
            Limpiar
          </Button>
        </div>
      </div>

      {/* Context Selector */}
      <Card className="glass">
        <CardContent className="pt-4">
          <div className="flex flex-col sm:flex-row sm:items-center gap-4">
            <div className="flex items-center gap-3">
              <MessageSquare className="w-5 h-5 text-slate-400" />
              <span className="text-sm text-slate-300">Contexto del partido:</span>
            </div>
            <div className="relative flex-1 sm:w-80">
              <Button
                variant="outline"
                className={cn('w-full justify-between', contextMatchId && 'border-emerald-500/50 bg-emerald-500/5')}
                onClick={() => setShowMatchSelector(!showMatchSelector)}
              >
                <span className="text-left flex-1">
                  {contextMatch
                    ? `${formatMatchLabel(contextMatch)} (${contextMatch.minuto_juego ?? 0}')`
                    : contextMatchId != null
                      ? `Partido #${contextMatchId}`
                      : 'General (sin contexto específico)'
                  }
                </span>
                <X className="w-4 h-4 ml-2 flex-shrink-0" onClick={(e) => { e.stopPropagation(); setContextMatchId(null); }} />
              </Button>
              {showMatchSelector && liveMatches.length > 0 && (
                <div className="absolute top-full left-0 right-0 mt-1 bg-slate-900 border border-slate-700 rounded-lg shadow-xl z-10 max-h-60 overflow-y-auto">
                  {liveMatches.map((match, index) => {
                    const { local, visitante } = getTeamsFromJuega(match.juega);
                    return (
                      <button
                        key={`${match.id_partido}-${index}`}
                        onClick={() => { setContextMatchId(match.id_partido); setShowMatchSelector(false); }}
                        className={cn('w-full px-4 py-3 text-left hover:bg-slate-800 transition-colors', contextMatchId === match.id_partido && 'bg-emerald-500/10')}
                      >
                        <div className="flex items-center justify-between">
                          <span className="font-medium text-white">{local?.nombre} vs {visitante?.nombre}</span>
                          <Badge variant="success" size="sm" dot>EN JUEGO</Badge>
                        </div>
                        <p className="text-xs text-slate-400 mt-1">Competición {match.id_competicion} · {match.minuto_juego}&apos; · {match.resultado_local}-{match.resultado_visitante}</p>
                      </button>
                    );
                  })}
                  <button
                    onClick={() => { setContextMatchId(null); setShowMatchSelector(false); }}
                    className="w-full px-4 py-3 text-left hover:bg-slate-800 transition-colors text-slate-400"
                  >
                    Sin contexto (general)
                  </button>
                </div>
              )}
            </div>
            {matchConnected && contextMatchId && (
              <Badge variant="success" size="sm" dot className="flex items-center gap-1">
                <span className="w-2 h-2 bg-emerald-400 rounded-full animate-pulse" />
                Conectado al WebSocket del partido
              </Badge>
            )}
          </div>
        </CardContent>
      </Card>

      {/* Chat Area */}
      <Card className="glass flex-1 flex flex-col min-h-[500px]">
        <div className="flex-1 overflow-hidden">
          <ScrollArea className="h-full p-6 space-y-6">
            {messages.length === 0 && showQuickQueries && (
              <div className="flex flex-col items-center justify-center h-full min-h-[300px] text-center">
                <div className="w-16 h-16 rounded-2xl bg-emerald-500/15 border border-emerald-500/30 text-emerald-400 flex items-center justify-center mb-4">
                  <Bot className="w-8 h-8" />
                </div>
                <h3 className="text-xl font-semibold text-white mb-2">¡Hola! Soy el Asistente Cacique</h3>
                <p className="text-slate-400 mb-6 max-w-md">
                  Puedo analizar partidos en vivo, explicar probabilidades, revisar estadísticas de equipos y responder preguntas tácticas usando datos en tiempo real de nuestra base de datos.
                </p>
                <div className="flex flex-wrap gap-2 justify-center w-full max-w-md">
                  {QUICK_QUERIES.map((query) => (
                    <button
                      key={query}
                      onClick={() => handleQuickQuery(query)}
                      className="px-4 py-2 text-sm text-slate-300 bg-slate-800/50 border border-slate-700 rounded-lg hover:bg-slate-700 hover:text-white hover:border-slate-600 transition-all whitespace-nowrap"
                    >
                      {query}
                    </button>
                  ))}
                </div>
              </div>
            )}

            {messages.map((message, index) => (
              <div
                key={index}
                className={cn('flex gap-3 animate-fade-in', message.role === 'user' && 'flex-row-reverse')}
              >
                <Avatar
                  size="sm"
                  src={null}
                  fallback={message.role === 'user' ? 'Tú' : 'CA'}
                  className={cn(
                    'flex-shrink-0 mt-0.5',
                    message.role === 'user' ? 'bg-slate-700' : 'bg-emerald-500/15 border border-emerald-500/30 text-emerald-400'
                  )}
                />
                <div
                  className={cn(
                    'max-w-[80%] px-4 py-3 rounded-2xl text-sm leading-relaxed',
                    message.role === 'user'
                      ? 'bg-emerald-600/20 text-white border border-emerald-500/30 rounded-tr-sm'
                      : 'bg-slate-800/50 text-slate-100 border border-slate-700 rounded-tl-sm'
                  )}
                >
                  {message.content}
                </div>
              </div>
            ))}

            {isLoading && (
              <div className="flex gap-3 animate-fade-in">
                <Avatar size="sm" src={null} fallback="CA" className="bg-emerald-500/15 border border-emerald-500/30 text-emerald-400 flex-shrink-0 mt-0.5" />
                <div className="bg-slate-800/50 px-4 py-3 rounded-2xl border border-slate-700 rounded-tl-sm">
                  <div className="flex gap-1">
                    <span className="w-2 h-2 bg-slate-500 rounded-full animate-bounce" style={{ animationDelay: '0ms' }} />
                    <span className="w-2 h-2 bg-slate-500 rounded-full animate-bounce" style={{ animationDelay: '150ms' }} />
                    <span className="w-2 h-2 bg-slate-500 rounded-full animate-bounce" style={{ animationDelay: '300ms' }} />
                  </div>
                </div>
              </div>
            )}

            <div ref={messagesEndRef} />
          </ScrollArea>
        </div>

        {/* Sources */}
        {lastResponse && lastResponse.sources.length > 0 && (
          <div className="border-t border-slate-800/60 p-4">
            <div className="flex items-center gap-2 flex-wrap">
              <span className="text-xs text-slate-500">Fuentes consultadas:</span>
              {lastResponse.sources.map((source, i) => (
                <Badge key={i} variant="outline" size="sm" className="gap-1">
                  <Database className="w-3 h-3" />
                  {source}
                </Badge>
              ))}
              <Badge variant={lastResponse.used_llm ? 'info' : 'success'} size="sm" className="gap-1">
                {lastResponse.used_llm ? (
                  <>
                    <Sparkles className="w-3 h-3" />
                    IA + BD
                  </>
                ) : (
                  <>
                    <Zap className="w-3 h-3" />
                    Motor Analítico BD
                  </>
                )}
              </Badge>
              {lastResponse.context && (
                <button
                  onClick={() => copyToClipboard(JSON.stringify(lastResponse.context, null, 2))}
                  className="p-1.5 text-slate-500 hover:text-white transition-colors"
                  title="Copiar contexto completo"
                >
                  <Copy className="w-4 h-4" />
                </button>
              )}
            </div>
          </div>
        )}

        {/* Quick Queries */}
        {showQuickQueries && messages.length > 0 && messages.length <= 2 && (
          <div className="border-t border-slate-800/60 p-4">
            <p className="text-xs text-slate-500 mb-3">Consultas rápidas:</p>
            <div className="flex flex-wrap gap-2">
              {QUICK_QUERIES.map((query) => (
                <button
                  key={query}
                  onClick={() => handleQuickQuery(query)}
                  className="px-3 py-1.5 text-xs text-slate-300 bg-slate-800/50 border border-slate-700 rounded-full hover:bg-slate-700 hover:text-white hover:border-slate-600 transition-all whitespace-nowrap"
                >
                  {query}
                </button>
              ))}
            </div>
          </div>
        )}

        {/* Input */}
        <form onSubmit={handleSend} className="p-4 border-t border-slate-800/60">
          <div className="flex gap-2">
            <Input
              ref={inputRef}
              type="text"
              value={input}
              onChange={(e) => setInput(e.target.value)}
              placeholder="Pregunta al Asistente Cacique..."
              className="flex-1 bg-slate-800/50 border-slate-700 focus:border-emerald-500"
              disabled={isLoading}
            />
            <Button
              type="submit"
              size="lg"
              isLoading={isLoading}
              disabled={!input.trim() || isLoading}
              className="bg-emerald-600 hover:bg-emerald-500 disabled:bg-slate-700 px-6"
            >
              <Send className="w-5 h-5" />
            </Button>
          </div>
        </form>
      </Card>
    </div>
  );
}
