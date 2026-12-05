import { useState, useRef, useEffect } from 'react';
import { useChat } from '../hooks/useChat';
import { getKnowledgeOverview, KnowledgeOverview } from '../utils/api';
import './MainPage.css';
import AnswerMarkdown from '../components/AnswerMarkdown';

const TOPICS = [
  { id: 'admissions', label: 'Admissions', caption: 'Applications & requirements', prompt: 'How can I apply for undergraduate admission?',
    questions: ['What are the English language requirements for international applicants?'] },
  { id: 'tuition_scholarships', label: 'Tuition & scholarships', caption: 'Fees & funding opportunities', prompt: 'What scholarships are available?',
    questions: ['How much is tuition for ordinary programmes?'] },
  { id: 'programmes', label: 'Programmes', caption: 'Find your field of study', prompt: 'What undergraduate programmes does BNBU offer?',
    questions: ['Where is the 2026 undergraduate handbook?'] },
  { id: 'accommodation', label: 'Accommodation', caption: 'Rooms & student living', prompt: 'How do Phase I and Phase II accommodation differ?',
    questions: ['What room types are available in Phase I?'] },
  { id: 'facilities', label: 'Campus facilities', caption: 'Explore your surroundings', prompt: 'Where can I find the official BNBU campus map?',
    questions: ['Where can I see official BNBU campus photos?'] },
];

const SUGGESTIONS = [
  { topic: TOPICS[0], label: 'ADMISSIONS', text: 'How can I apply to BNBU?' },
  { topic: TOPICS[1], label: 'SCHOLARSHIPS', text: 'What scholarships are available?' },
  { topic: TOPICS[2], label: 'PROGRAMMES', text: 'Explore undergraduate programmes' },
  { topic: TOPICS[3], label: 'CAMPUS LIFE', text: 'Learn about student accommodation' },
];

function TopicIcon({ topic }: { topic: string }) {
  const paths: Record<string, React.ReactNode> = {
    admissions: <><path d="m2 9 10-5 10 5-10 5Z" /><path d="M6 11v6c4 3 8 3 12 0v-6M22 9v7" /></>,
    tuition_scholarships: <><path d="M20 8V5H5a2 2 0 0 0 0 4h16v11H5a2 2 0 0 1-2-2V7" /><path d="M21 12h-5v5h5M17 14.5h1" /></>,
    programmes: <><path d="M12 6c-3-2-6-2-10-1v15c4-1 7-1 10 1 3-2 6-2 10-1V5c-4-1-7-1-10 1Zm0 0v15" /></>,
    accommodation: <><path d="m3 10 9-8 9 8M5 8v13h14V8M9 21v-8h6v8" /></>,
    facilities: <><path d="M20 10c0 6-8 12-8 12S4 16 4 10a8 8 0 1 1 16 0Z" /><circle cx="12" cy="10" r="3" /></>,
  };
  return <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.7" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true" focusable="false">{paths[topic]}</svg>;
}

export default function MainPage() {
  const { messages, isLoading, sendMessage, clearMessages } = useChat();
  const [input, setInput] = useState('');
  const [activeTopic, setActiveTopic] = useState<string | null>(null);
  const [overview, setOverview] = useState<KnowledgeOverview | null>(null);
  const [statusError, setStatusError] = useState('');
  const bottomRef = useRef<HTMLDivElement>(null);
  const inputRef = useRef<HTMLInputElement>(null);

  useEffect(() => {
    let active = true;
    const refresh = () => {
      getKnowledgeOverview().then(data => {
        if (active) { setOverview(data); setStatusError(''); }
      }).catch(() => {
        if (active) { setOverview(null); setStatusError('University information is temporarily unavailable'); }
      });
    };
    refresh();
    window.addEventListener('focus', refresh);
    return () => { active = false; window.removeEventListener('focus', refresh); };
  }, [messages.length]);
  useEffect(() => {
    if (messages.length || isLoading) bottomRef.current?.scrollIntoView({ behavior: 'smooth' });
  }, [messages, isLoading]);

  const chooseTopic = (prompt: string, topicId?: string) => {
    setInput(prompt);
    setActiveTopic(topicId ?? null);
    inputRef.current?.focus();
  };
  const startNewChat = () => {
    clearMessages();
    setInput('');
    setActiveTopic(null);
    bottomRef.current?.parentElement?.scrollTo({ top: 0 });
    inputRef.current?.focus();
  };
  const submit = (event: React.FormEvent) => {
    event.preventDefault();
    if (!input.trim() || isLoading) return;
    const question = input;
    setInput('');
    void sendMessage(question);
  };

  return (
    <div className="campus-app">
      <header className="site-header">
        <a className="brand" href="/" aria-label="BNBU chatbot home"><span className="wordmark">BNBU<span> /</span></span><span className="brand-caption">YOUR CAMPUS. YOUR POSSIBILITIES.</span></a>
        <div className="header-identity"><a className="header-section" href="https://www.bnbu.edu.cn/en/" target="_blank" rel="noopener noreferrer">Explore BNBU</a><span className="header-divider" /><span className="header-caption">INFORMATION ASSISTANT</span></div>
        <button className="new-chat" onClick={startNewChat} disabled={isLoading}>New chat <span aria-hidden="true">＋</span></button>
      </header>
      <aside className="topic-panel">
        <div className="topic-navigation">
        <p className="section-label"><span>EXPLORE</span>YOUR POSSIBILITIES</p>
        <nav aria-label="Common questions by topic">
          {TOPICS.map(topic => <section className="topic-group" key={topic.id} aria-labelledby={`topic-${topic.id}`}>
            <h2 className="topic-heading" id={`topic-${topic.id}`}>
              <button className={'topic-button' + (activeTopic === topic.id ? ' active' : '')} disabled={isLoading} aria-pressed={activeTopic === topic.id} onClick={() => chooseTopic(topic.prompt, topic.id)}>
                <TopicIcon topic={topic.id} /><span>{topic.label}<small>{topic.caption}</small></span>
              </button>
            </h2>
            {activeTopic === topic.id && <ul className="topic-questions">
              {[topic.prompt, ...topic.questions].map(question => <li key={question}>
                <button className="topic-question" disabled={isLoading} onClick={() => chooseTopic(question, topic.id)}>
                  <span>{question}</span><span className="question-arrow" aria-hidden="true">↗</span>
                </button>
              </li>)}
            </ul>}
          </section>)}
        </nav>
        </div>
        <div className="sidebar-note"><span className="sidebar-index" aria-hidden="true">01 — 05</span><strong>Know more.<br />Go further.</strong><p>Choose a topic or ask your own question.</p></div>
      </aside>
      <main className="chat-panel">
        <div className="edge-decoration" aria-hidden="true"><span>DISCOVER</span><small>KNOWLEDGE OPENS POSSIBILITIES</small></div>
        <header className="page-header">
          <h1>Ask about BNBU</h1><span>YOUR NEXT CHAPTER STARTS HERE</span>
        </header>
        <div className={'kb-status' + (statusError ? ' status-error' : '')} role="status">
          <span className="status-dot" />
          {statusError || (overview ? overview.entry_count || overview.document_count ? 'English · Official university information' : 'University information will be available soon.' : 'Checking availability…')}
        </div>
        <section className="conversation" aria-label="Chat messages" aria-live="polite" aria-relevant="additions text">
          {!messages.length && <div className="welcome">
            <div className="welcome-content">
            <p className="welcome-label"><span aria-hidden="true">01 /</span> YOUR CAMPUS. YOUR STORY.</p>
            <h2><span>Every question.</span><em>A new possibility.</em></h2>
            <p className="welcome-description">From your first application to everyday campus life,<br />find your next step at BNBU.</p>
            <div className="suggestions-heading"><h3>A place to begin</h3><span>EXPLORE THE POSSIBILITIES</span></div>
            <div className="suggestions">{SUGGESTIONS.map(suggestion =>
              <button key={suggestion.topic.id} disabled={isLoading} onClick={() => chooseTopic(suggestion.topic.prompt, suggestion.topic.id)}><span className="suggestion-label">{suggestion.label} <span aria-hidden="true">↗</span></span><span>{suggestion.text}</span></button>
            )}</div>
            </div>
          </div>}
          {messages.map(message => <article className={'message ' + message.role} key={message.id}>
            <div className="message-author">{message.role === 'user' ? 'YOU' : 'BNBU ASSISTANT'}</div>
            <div className={`message-body${message.role === 'assistant' ? ' markdown-answer' : ''}`}>
              {message.role === 'assistant' ? <AnswerMarkdown content={message.content} /> : message.content}
            </div>
            {!!message.sources?.length && <div className="sources">
              <span>Sources</span>
              <ul>{message.sources.map(source => <li key={source.id}>
                <a href={source.source_url} target="_blank" rel="noopener noreferrer">{source.source_title} ↗</a>
                <small>{TOPICS.find(t => t.id === source.category)?.label}
                  {source.applicant_group && source.applicant_group !== 'all' &&  ` · ${source.applicant_group} applicants`}
                  {source.applicable_year &&  ` · ${source.applicable_year}`}
                  {source.evidence_type === 'document' && source.section && ` · ${source.section}`}
                </small>
              </li>)}</ul>
            </div>}
          </article>)}
          {isLoading && <div className="thinking" role="status">Looking for relevant information…</div>}
          <div ref={bottomRef} />
        </section>
        <div className="composer">
          <form onSubmit={submit}>
            <label className="sr-only" htmlFor="question">Your question in English</label>
            <input id="question" ref={inputRef} value={input} onChange={event => setInput(event.target.value)} placeholder="Ask anything about BNBU…" maxLength={2000} disabled={isLoading} autoComplete="off" />
            <button type="submit" disabled={isLoading || !input.trim()}>{isLoading ? 'Searching…' : 'Send'} <span aria-hidden="true">↗</span></button>
          </form>
          <p>Answers use official university information. Check the linked sources for applicable dates and details.</p>
        </div>
      </main>
    </div>
  );
}

