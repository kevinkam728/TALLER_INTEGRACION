'use client';

import { useState, useRef, useEffect, FormEvent } from 'react';
import { cn } from '@/lib/utils';
import { api } from '@/lib/api';
import type { ChatMessage, ChatResponse } from '@/lib/types';
import { Button } from '@/components/ui/button';
import { Input } from '@/components/ui/input';
import { ScrollArea } from '@/components/ui/scroll-area';
import { Card } from '@/components/ui/card';
import { Badge } from '@/components/ui/badge';
import { Separator } from '@/components/ui/separator';
import { Avatar } from '@/components/ui/avatar';
import {
  Bot,
  X,
  Send,
  Loader2,
  ChevronDown,
  ChevronUp,
  Sparkles,
  Database,
  Zap,
  Copy,
  Check,
} from 'lucide-react';

const QUICK_QUERIES = [
  '¿Cómo va el partido actual?',
  'Explica la probabilidad de local',
  '¿Qué jugadores están en forma?',
  'Análisis táctico del encuentro',
  'Historial entre estos equipos',
  'Pronóstico para el segundo tiempo',
];

export function ChatWidget() {
  const [isOpen, setIsOpen] = useState(false);
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [input, setInput] = useState('');
  const [isLoading, setIsLoading] = useState(false);
  const [contextMatchId, setContextMatchId] = useState<number | null>(null);
  const [showQuickQueries, setShowQuickQueries] = useState(true);
  const [lastResponse, setLastResponse] = useState<ChatResponse | null>(null);
  const messagesEndRef = useRef<HTMLDivElement>(null);
  const inputRef = useRef<HTMLInputElement>(null);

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
    setMessages((prev) => [...prev, userMessage]);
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

      setMessages((prev) => [...prev, { role: 'assistant', content: response.reply }]);
      setLastResponse(response);
    } catch (error) {
      setMessages((prev) => [...prev, { role: 'assistant', content: 'Error al conectar con el asistente. Inténtalo de nuevo.' }]);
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

  const toggleWidget = () => {
    setIsOpen(!isOpen);
    if (!isOpen && messages.length === 0) {
      setMessages([{ role: 'assistant', content: '¡Hola! Soy el Asistente Cacique. ¿En qué puedo ayudarte con el análisis del fútbol hoy?' }]);
    }
  };

  return (
    <>
      {/* Floating Button */}
      <button
        onClick={toggleWidget}
        className="fixed bottom-6 right-6 z-50 flex items-center justify-center h-12 w-12 rounded-full bg-slate-950/85 backdrop-blur-md border border-emerald-500/35 text-emerald-400 shadow-lg shadow-black/50 transition-colors hover:bg-emerald-500/15 hover:border-emerald-400/60 hover:text-emerald-300 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-emerald-500/50"
        aria-label={isOpen ? 'Cerrar asistente' : 'Abrir asistente Cacique'}
        aria-expanded={isOpen}
      >
        <Bot className="w-5 h-5" />
      </button>

      {/* Chat Panel */}
      {isOpen && (
        <div className="fixed bottom-6 right-6 z-50 w-full max-w-md h-[500px] max-h-[70vh] flex flex-col animate-slide-up">
          {/* Header */}
          <Card className="flex-1 flex flex-col overflow-hidden glass">
            <div className="flex items-center justify-between p-4 border-b border-slate-800/60">
              <div className="flex items-center gap-3">
                <div className="w-10 h-10 rounded-lg bg-emerald-500/15 border border-emerald-500/30 text-emerald-400 flex items-center justify-center">
                  <Bot className="w-5 h-5" />
                </div>
                <div>
                  <h3 className="font-semibold text-white">Asistente Cacique</h3>
                  <p className="text-xs text-slate-400">
                    {contextMatchId ? `Contexto: Partido #${contextMatchId}` : 'Contexto general'}
                  </p>
                </div>
              </div>
              <button
                onClick={toggleWidget}
                className="p-1.5 rounded-lg text-slate-400 hover:text-white hover:bg-slate-800 transition-colors"
                aria-label="Cerrar chat"
              >
                <X className="w-5 h-5" />
              </button>
            </div>

            {/* Messages */}
            <ScrollArea className="flex-1 p-4 space-y-4 overflow-y-auto">
              {messages.map((message, index) => (
                <div
                  key={`chat-message-${index}`}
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
                      'max-w-[75%] px-4 py-2.5 rounded-2xl text-sm leading-relaxed',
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
                  <div className="bg-slate-800/50 px-4 py-2.5 rounded-2xl border border-slate-700 rounded-tl-sm">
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

            {/* Sources badges */}
            {lastResponse && lastResponse.sources.length > 0 && (
              <div className="px-4 py-2 border-t border-slate-800/60">
                <div className="flex items-center gap-2 flex-wrap">
                  <span className="text-xs text-slate-500">Fuentes:</span>
                  {lastResponse.sources.map((source, i) => (
                    <Badge key={`chat-source-${i}-${source}`} variant="outline" size="sm" className="gap-1">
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
                      title="Copiar contexto"
                    >
                      <Copy className="w-4 h-4" />
                    </button>
                  )}
                </div>
              </div>
            )}

            {/* Quick Queries */}
            {showQuickQueries && messages.length <= 1 && (
              <div className="px-4 pb-4 border-t border-slate-800/60">
                <p className="text-xs text-slate-500 mb-2">Consultas rápidas:</p>
                <div className="flex flex-wrap gap-2">
                  {QUICK_QUERIES.map((query, i) => (
                    <button
                      key={`quick-query-${i}-${query}`}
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
                  size="icon"
                  isLoading={isLoading}
                  disabled={!input.trim() || isLoading}
                  className="bg-emerald-600 hover:bg-emerald-500 disabled:bg-slate-700"
                >
                  <Send className="w-4 h-4" />
                </Button>
              </div>
            </form>
          </Card>
        </div>
      )}
    </>
  );
}