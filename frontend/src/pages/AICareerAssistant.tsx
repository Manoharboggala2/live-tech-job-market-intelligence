import { useState, useRef, useEffect } from 'react';
import { Send, Bot, User, Sparkles } from 'lucide-react';
import PageHeader from '../components/common/PageHeader';
import DataTable from '../components/common/DataTable';
import { suggestedQuestions, mockChatResponses, defaultChatResponse } from '../data/mockData';
import type { ChatMessage } from '../types';

export default function AICareerAssistant() {
  const [messages, setMessages] = useState<ChatMessage[]>([
    {
      id: '0',
      role: 'assistant',
      content: 'Hello! I\'m your AI Career Assistant. I can help you explore tech job market trends, salary benchmarks, skill demand, and career paths. Ask me anything or try one of the suggested questions below.',
      timestamp: new Date(),
    },
  ]);
  const [input, setInput] = useState('');
  const [isTyping, setIsTyping] = useState(false);
  const messagesEndRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    messagesEndRef.current?.scrollIntoView({ behavior: 'smooth' });
  }, [messages]);

  const handleSend = (text: string) => {
    if (!text.trim()) return;
    const userMsg: ChatMessage = {
      id: Date.now().toString(),
      role: 'user',
      content: text.trim(),
      timestamp: new Date(),
    };
    setMessages((prev) => [...prev, userMsg]);
    setInput('');
    setIsTyping(true);

    setTimeout(() => {
      const response = mockChatResponses[text.trim()] || defaultChatResponse;
      const assistantMsg: ChatMessage = {
        id: (Date.now() + 1).toString(),
        role: 'assistant',
        content: response.content,
        timestamp: new Date(),
        data: response.data,
      };
      setMessages((prev) => [...prev, assistantMsg]);
      setIsTyping(false);
    }, 800);
  };

  const handleSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    handleSend(input);
  };

  return (
    <div className="flex flex-col h-[calc(100vh-7.5rem)]">
      <PageHeader title="AI Career Assistant" description="Get personalized career insights powered by market data (demo mode)" />

      <div className="flex-1 bg-white border border-gray-200 rounded-lg flex flex-col overflow-hidden">
        <div className="flex-1 overflow-y-auto p-5 space-y-4">
          {messages.map((msg) => (
            <div key={msg.id} className={`flex gap-3 ${msg.role === 'user' ? 'justify-end' : ''}`}>
              {msg.role === 'assistant' && (
                <div className="w-8 h-8 rounded-lg bg-blue-50 flex items-center justify-center flex-shrink-0">
                  <Bot size={16} className="text-blue-600" />
                </div>
              )}
              <div className={`max-w-[70%] ${msg.role === 'user' ? 'bg-blue-500 text-white rounded-2xl rounded-br-md px-4 py-2.5' : 'bg-gray-50 text-gray-800 rounded-2xl rounded-bl-md px-4 py-3'}`}>
                <p className="text-sm leading-relaxed">{msg.content}</p>
                {msg.data && (
                  <div className="mt-3 bg-white rounded-lg border border-gray-200 overflow-hidden">
                    {msg.data.title && (
                      <div className="px-4 py-2.5 bg-gray-50 border-b border-gray-100">
                        <p className="text-xs font-semibold text-gray-700">{msg.data.title}</p>
                      </div>
                    )}
                    {msg.data.type === 'table' && msg.data.headers && msg.data.rows && (
                      <DataTable headers={msg.data.headers} rows={msg.data.rows} />
                    )}
                    {msg.data.type === 'list' && msg.data.items && (
                      <ul className="p-4 space-y-1.5">
                        {msg.data.items.map((item, i) => (
                          <li key={i} className="text-sm text-gray-700">{item}</li>
                        ))}
                      </ul>
                    )}
                    {msg.data.type === 'card' && msg.data.items && (
                      <div className="p-4 space-y-2">
                        {msg.data.items.map((item, i) => (
                          <p key={i} className="text-sm text-gray-700">{item}</p>
                        ))}
                      </div>
                    )}
                    {msg.data.type === 'chart' && (
                      <div className="p-4 flex items-center justify-center h-32 text-gray-400 text-sm">
                        📊 Chart visualization will render here when connected to live data
                      </div>
                    )}
                  </div>
                )}
              </div>
              {msg.role === 'user' && (
                <div className="w-8 h-8 rounded-full bg-blue-500 flex items-center justify-center flex-shrink-0">
                  <User size={14} className="text-white" />
                </div>
              )}
            </div>
          ))}

          {isTyping && (
            <div className="flex gap-3">
              <div className="w-8 h-8 rounded-lg bg-blue-50 flex items-center justify-center flex-shrink-0">
                <Bot size={16} className="text-blue-600" />
              </div>
              <div className="bg-gray-50 rounded-2xl rounded-bl-md px-4 py-3">
                <div className="flex gap-1">
                  <div className="w-2 h-2 bg-gray-400 rounded-full animate-bounce" style={{ animationDelay: '0ms' }} />
                  <div className="w-2 h-2 bg-gray-400 rounded-full animate-bounce" style={{ animationDelay: '150ms' }} />
                  <div className="w-2 h-2 bg-gray-400 rounded-full animate-bounce" style={{ animationDelay: '300ms' }} />
                </div>
              </div>
            </div>
          )}
          <div ref={messagesEndRef} />
        </div>

        {messages.length <= 1 && (
          <div className="px-5 pb-3">
            <div className="flex items-center gap-1.5 mb-2">
              <Sparkles size={14} className="text-amber-500" />
              <span className="text-xs font-medium text-gray-500">Suggested questions</span>
            </div>
            <div className="flex flex-wrap gap-2">
              {suggestedQuestions.map((q) => (
                <button key={q} onClick={() => handleSend(q)} className="px-3 py-1.5 text-xs bg-gray-100 text-gray-700 rounded-lg hover:bg-gray-200 transition-colors border border-gray-200">
                  {q}
                </button>
              ))}
            </div>
          </div>
        )}

        <form onSubmit={handleSubmit} className="border-t border-gray-200 p-4 flex gap-3">
          <input
            type="text"
            value={input}
            onChange={(e) => setInput(e.target.value)}
            placeholder="Ask about job trends, skills, salaries..."
            className="flex-1 px-4 py-2.5 text-sm border border-gray-200 rounded-lg bg-white text-gray-900 placeholder-gray-400 focus:outline-none focus:ring-2 focus:ring-blue-500/20 focus:border-blue-500"
            disabled={isTyping}
          />
          <button type="submit" disabled={!input.trim() || isTyping} className="px-4 py-2.5 bg-blue-500 text-white rounded-lg hover:bg-blue-600 disabled:opacity-50 disabled:cursor-not-allowed transition-colors">
            <Send size={16} />
          </button>
        </form>
      </div>
    </div>
  );
}
