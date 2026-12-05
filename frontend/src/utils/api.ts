const API_BASE_URL = (import.meta.env.VITE_API_URL || '').replace(/\/$/, '');

export interface Source {
  id: string;
  category: string;
  subcategory: string;
  source_title: string;
  source_url: string;
  applicant_group?: string | null;
  applicable_year?: string | null;
  evidence_type?: 'faq' | 'document' | null;
  section?: string | null;
  document_id?: string | null;
}
export type AnswerStatus = 'answered' | 'partial' | 'insufficient_evidence';
export interface AnswerPart {
  topic: string;
  title: string;
  question: string;
  phase?: string | null;
  dimension?: string | null;
  status: AnswerStatus;
  answer: string;
  sources: string[];
}
export interface ChatResponse {
  response: string;
  success: boolean;
  error?: string;
  sources: Source[];
  matched: boolean;
  answer_mode: 'faq' | 'document' | 'generated' | 'fallback' | 'composite';
  answer_status: AnswerStatus;
  parts: AnswerPart[];
  retrieval?: { faq_count: number; document_chunk_count: number };
}
export interface KnowledgeOverview {
  entry_count: number;
  document_count?: number;
  document_chunk_count?: number;
  categories: {
    id: string;
    label: string;
    count: number;
    document_count?: number;
    subcategories: { id: string; count: number }[];
  }[];
}
async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const controller = new AbortController();
  const timeout = window.setTimeout(() => controller.abort(), 75000);
  try {
    const response = await fetch(API_BASE_URL + path, { ...init, signal: controller.signal });
    if (!response.ok) {
      const body = await response.json().catch(() => null);
      throw new Error(typeof body?.detail === 'string' ? body.detail : 'The service could not process this request. Please try again.');
    }
    return await response.json();
  } catch (error) {
    if (error instanceof DOMException && error.name === 'AbortError') {
      throw new Error('The request timed out. Please try again.');
    }
    throw error;
  } finally {
    window.clearTimeout(timeout);
  }
}
export function sendChatMessage(message: string, sessionId?: string): Promise<ChatResponse> {
  return request('/api/chat', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ message, session_id: sessionId }),
  });
}
export function getKnowledgeOverview(): Promise<KnowledgeOverview> {
  return request('/api/knowledge-base');
}

