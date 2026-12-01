import { useState, useCallback, useRef } from 'react';
import { sendChatMessage, Source, ChatResponse } from '../utils/api';

export interface Message {
  id: string;
  role: 'user' | 'assistant';
  content: string;
  timestamp: Date;
  sources?: Source[];
  answerMode?: ChatResponse['answer_mode'];
}
export function useChat(sessionId?: string) {
  const [messages, setMessages] = useState<Message[]>([]);
  const [isLoading, setIsLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const pending = useRef(false);
  const sendMessage = useCallback(async (content: string) => {
    if (!content.trim() || pending.current) return;
    pending.current = true;
    setIsLoading(true);
    setError(null);
    setMessages(prev => [...prev, {
      id: crypto.randomUUID(), role: 'user', content: content.trim(), timestamp: new Date(),
    }]);
    try {
      const response = await sendChatMessage(content.trim(), sessionId);
      if (!response.success) throw new Error(response.error || 'Unable to answer. Please try again.');
      setMessages(prev => [...prev, {
        id: crypto.randomUUID(), role: 'assistant', content: response.response,
        timestamp: new Date(), sources: response.sources, answerMode: response.answer_mode,
      }]);
    } catch (err) {
      const message = err instanceof Error ? err.message : 'Unable to reach the service.';
      setError(message);
      setMessages(prev => [...prev, {
        id: crypto.randomUUID(), role: 'assistant',
        content: 'Unable to answer right now. ' + message, timestamp: new Date(),
      }]);
    } finally {
      pending.current = false;
      setIsLoading(false);
    }
  }, [sessionId]);
  const clearMessages = useCallback(() => {
    if (pending.current) return;
    setMessages([]);
    setError(null);
  }, []);
  return { messages, isLoading, error, sendMessage, clearMessages };
}

