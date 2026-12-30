import { useEffect, useMemo, useRef, useState } from 'react';
import {
  CircleAlert,
  Cloud,
  Cpu,
  Download,
  GraduationCap,
  Image as ImageIcon,
  Mic,
  RotateCcw,
  Send,
  ShieldCheck,
  Sparkles,
  Square,
  Upload,
  X,
} from 'lucide-react';
import AgentOrb from './AgentOrb.jsx';
import '../agent-orb.css';
import '../starvector.css';
import {
  apiFetch,
  getSavedBackendUrl,
  isLocalBrowserHost,
  readApiJson,
  resolveApiBase,
  setSavedBackendUrl,
  streamAiChat,
} from '../api.js';

const SKSI_SYSTEM_PROMPT =
  'You are SKSI, a thoughtful, practical student career mentor inside CarrierCompass. ' +
  'Give clear, encouraging, step-by-step guidance on study plans, projects, skills, and career preparation.';

const providers = [
  {
    id: 'carriercompass',
    name: 'CarrierCompass AI',
    kind: 'MASTER ASSISTANT',
    description: 'Choose Cloud AI (zero setup) or Local Ollama (Qwen3:8B + MCP tools).',
    icon: Sparkles,
    color: 'green',
    prompts: [
      'Build me a weekly study plan for full-stack development',
      'What should I build for my portfolio?',
      'Help me choose my next skill',
    ],
  },
  {
    id: 'sksi',
    name: 'Ask SKSI',
    kind: 'CAREER GUIDE',
    description: 'Focused academic, project, and career guidance via Cloud AI or Local Ollama.',
    icon: GraduationCap,
    color: 'purple',
    prompts: [
      'Review what projects help me stand out for internships',
      'How should I structure my next 4 weeks of interview prep?',
      'Compare backend vs full-stack career paths',
    ],
  },
  {
    id: 'starvector',
    name: 'Image to SVG',
    kind: 'LOCAL IMAGE TOOL',
    description: 'Turn a picture into an editable vector graphic.',
    icon: ImageIcon,
    color: 'blue',
    prompts: [],
  },
  {
    id: 'whisper',
    name: 'Whisper Transcription',
    kind: 'SPEECH TO TEXT',
    description: 'Turn an audio recording into editable text.',
    icon: Mic,
    color: 'blue',
    prompts: [],
  },
];

function renderAnswer(content) {
  const linkPattern = /\[([^\]]+)\]\((https?:\/\/[^\s)]+)\)/g;
  const parts = [];
  let lastIndex = 0;
  let match;
  let key = 0;

  while ((match = linkPattern.exec(content)) !== null) {
    if (match.index > lastIndex) parts.push(content.slice(lastIndex, match.index));
    parts.push(<a key={key++} href={match[2]} target="_blank" rel="noreferrer">{match[1]}</a>);
    lastIndex = linkPattern.lastIndex;
  }

  if (lastIndex < content.length) parts.push(content.slice(lastIndex));
  return parts;
}

export default function AgentStudio() {
  const [status, setStatus] = useState(null);
  const [provider, setProvider] = useState('carriercompass');
  const [aiEngine, setAiEngine] = useState(() => {
    try {
      return window.localStorage.getItem('cc-ai-engine') || '';
    } catch {
      return '';
    }
  });
  const [selectedModel, setSelectedModel] = useState('');
  const [mode, setMode] = useState('auto');
  const [conversationId, setConversationId] = useState(() => window.localStorage.getItem('cc-agent-conversation') || '');
  const [prompt, setPrompt] = useState('');
  const [messages, setMessages] = useState([]);
  const [busy, setBusy] = useState(false);
  const [elapsedSec, setElapsedSec] = useState(0);
  const [error, setError] = useState('');
  const [lastFailedText, setLastFailedText] = useState('');
  const [imageFile, setImageFile] = useState(null);
  const [imagePreview, setImagePreview] = useState('');
  const [audioFile, setAudioFile] = useState(null);
  const [backendUrlInput, setBackendUrlInput] = useState(
    () => getSavedBackendUrl() || (isLocalBrowserHost() ? '' : 'http://127.0.0.1:8000'),
  );
  const [activeBackend, setActiveBackend] = useState('');
  const bottom = useRef(null);
  const imageInput = useRef(null);
  const audioInput = useRef(null);
  const abortRef = useRef(null);
  const skipNextHistoryLoadRef = useRef(false);

  const refreshStatus = async (force = false) => {
    try {
      const base = await resolveApiBase(force);
      setActiveBackend(base || 'same-origin');
      const response = await fetch(`${base}/api/agents/status${force ? '?force=true' : ''}`);
      const data = await readApiJson(response, 'Could not load AI status.');
      setStatus(data);
      setAiEngine((current) => {
        if (current === 'cloudflare' || current === 'ollama') return current;
        if (data?.active_provider === 'cloudflare' || data?.active_provider === 'ollama') {
          return data.active_provider;
        }
        return data?.cloudflare?.available ? 'cloudflare' : 'ollama';
      });
    } catch {
      setStatus({
        ollama: { online: false, models: [], default_model: '' },
        cloudflare: { configured: false, available: false, models: [], default_model: '', error: 'Backend is unreachable.' },
        providers: {},
        active_provider: isLocalBrowserHost() ? 'ollama' : 'cloudflare',
        gemini: { configured: false },
        huggingface: { configured: false },
        sksi: { available: false },
        starvector: { ready: false },
        whisper: { available: false },
      });
    }
  };

  useEffect(() => {
    refreshStatus();
  }, []);

  useEffect(() => {
    if (!conversationId) return;
    if (skipNextHistoryLoadRef.current) {
      skipNextHistoryLoadRef.current = false;
      return;
    }
    apiFetch(`/api/conversations/${conversationId}/messages`)
      .then((response) => readApiJson(response))
      .then((data) => {
        if (data?.messages) setMessages(data.messages.map(({ role, content }) => ({ role, content })));
      })
      .catch(() => {});
  }, [conversationId]);

  useEffect(() => {
    bottom.current?.scrollIntoView({ behavior: 'smooth' });
  }, [messages]);

  useEffect(() => {
    if (!busy) {
      setElapsedSec(0);
      return;
    }
    const timer = window.setInterval(() => setElapsedSec((s) => s + 1), 1000);
    return () => window.clearInterval(timer);
  }, [busy]);

  useEffect(() => () => abortRef.current?.abort(), []);

  const active = providers.find((item) => item.id === provider) || providers[0];
  const isLocalChat = provider === 'carriercompass' || provider === 'sksi';

  const effectiveEngine = aiEngine || status?.active_provider || (status?.cloudflare?.available ? 'cloudflare' : 'ollama');
  const engineInfo = status?.providers?.[effectiveEngine] || status?.[effectiveEngine] || {};
  const availableModels = useMemo(() => engineInfo.models || [], [engineInfo]);

  useEffect(() => {
    if (!availableModels.length) {
      setSelectedModel(engineInfo.default_model || '');
      return;
    }
    if (!selectedModel || !availableModels.includes(selectedModel)) {
      setSelectedModel(engineInfo.default_model || availableModels[0]);
    }
  }, [effectiveEngine, availableModels, engineInfo.default_model]);

  function switchEngine(nextEngine) {
    setAiEngine(nextEngine);
    setSelectedModel('');
    setError('');
    try {
      window.localStorage.setItem('cc-ai-engine', nextEngine);
    } catch {}
  }

  function stopRequest() {
    abortRef.current?.abort();
    abortRef.current = null;
    setBusy(false);
  }

  async function send(text = prompt) {
    const value = text.trim();
    if ((!value && !(provider === 'starvector' && imageFile) && !(provider === 'whisper' && audioFile)) || busy) return;

    const selectedFile = provider === 'starvector' ? imageFile : null;
    const selectedPreview = provider === 'starvector' ? imagePreview : '';
    const selectedAudio = provider === 'whisper' ? audioFile : null;
    const userText = value || (selectedFile ? `Convert ${selectedFile.name} to SVG` : `Transcribe ${selectedAudio.name}`);

    setPrompt('');
    setError('');
    setLastFailedText('');
    setMessages((current) => [
      ...current,
      { role: 'user', content: userText, image: selectedPreview },
      { role: 'assistant', content: '', provider, engine: effectiveEngine, model: selectedModel },
    ]);
    setBusy(true);

    const controller = new AbortController();
    abortRef.current = controller;

    try {
      if (provider === 'starvector') {
        const form = new FormData();
        form.append('image', selectedFile);
        const response = await apiFetch('/api/starvector/convert', {
          method: 'POST',
          body: form,
          signal: controller.signal,
        });
        const data = await readApiJson(response, 'Image conversion failed.');
        setMessages((current) => {
          const next = [...current];
          next[next.length - 1] = {
            ...next[next.length - 1],
            content: 'Your SVG is ready.',
            svg: data.svg,
            filename: data.filename,
          };
          return next;
        });
        setImageFile(null);
        setImagePreview((current) => {
          if (current.startsWith('blob:')) URL.revokeObjectURL(current);
          return '';
        });
      } else if (provider === 'whisper') {
        const form = new FormData();
        form.append('audio', selectedAudio);
        const response = await apiFetch('/api/agents/transcribe', {
          method: 'POST',
          body: form,
          signal: controller.signal,
        });
        const data = await readApiJson(response, 'Audio transcription failed.');
        setMessages((current) => {
          const next = [...current];
          next[next.length - 1] = { ...next[next.length - 1], content: data.text || '(No speech detected.)' };
          return next;
        });
        setAudioFile(null);
        if (audioInput.current) audioInput.current.value = '';
      } else {
        const history = messages.slice(-10).map(({ role, content }) => ({ role, content }));
        const result = await streamAiChat(
          {
            message: value,
            history,
            mode,
            provider: effectiveEngine,
            model: selectedModel || undefined,
            allow_fallback: false,
            system_prompt: provider === 'sksi' ? SKSI_SYSTEM_PROMPT : undefined,
            conversation_id: conversationId || undefined,
          },
          {
            signal: controller.signal,
            onMeta: (meta) => {
              if (meta.conversation_id && meta.conversation_id !== conversationId) {
                skipNextHistoryLoadRef.current = true;
                setConversationId(meta.conversation_id);
                window.localStorage.setItem('cc-agent-conversation', meta.conversation_id);
              }
              setMessages((current) => {
                const next = [...current];
                next[next.length - 1] = {
                  ...next[next.length - 1],
                  engine: meta.provider || effectiveEngine,
                  model: meta.model || selectedModel,
                  tools_called: meta.tools_called || [],
                  collaboration: meta.collaboration,
                  research: meta.research,
                  fallback_reason: meta.fallback_used ? meta.fallback_reason : '',
                };
                return next;
              });
            },
            onToken: (_token, accumulated) => {
              setMessages((current) => {
                const next = [...current];
                next[next.length - 1] = {
                  ...next[next.length - 1],
                  content: accumulated,
                };
                return next;
              });
            },
          },
        );
        if (result?.conversation_id && result.conversation_id !== conversationId) {
          skipNextHistoryLoadRef.current = true;
          setConversationId(result.conversation_id);
          window.localStorage.setItem('cc-agent-conversation', result.conversation_id);
        }
        setMessages((current) => {
          const next = [...current];
          const last = next[next.length - 1];
          next[next.length - 1] = {
            ...last,
            content: last.content?.trim() || result?.response?.trim() || 'I could not generate a response for that request.',
          };
          return next;
        });
      }
    } catch (requestError) {
      if (requestError.name === 'AbortError') {
        setError('Request cancelled.');
        setLastFailedText(value);
      } else {
        setError(requestError.message || 'Could not reach your assistant.');
        setLastFailedText(value);
        refreshStatus();
      }
      setMessages((current) => current.slice(0, -1));
    } finally {
      abortRef.current = null;
      setBusy(false);
    }
  }

  const cloudAvailable = Boolean(status?.cloudflare?.available || status?.providers?.cloudflare?.available);
  const ollamaAvailable = Boolean(status?.ollama?.online || status?.providers?.ollama?.available);
  const chatReady = effectiveEngine === 'cloudflare' ? cloudAvailable : ollamaAvailable;

  const ready = isLocalChat
    ? chatReady
    : provider === 'starvector'
      ? status?.starvector?.ready
      : provider === 'whisper'
        ? status?.whisper?.available
        : false;

  const statusLabel = status === null
    ? 'CHECKING…'
    : ready
      ? (isLocalChat ? `${effectiveEngine === 'cloudflare' ? 'CLOUD AI' : 'LOCAL OLLAMA'} READY` : 'HERE WITH YOU')
      : (isLocalChat && engineInfo.reason === 'quota_exhausted' ? 'QUOTA REACHED' : 'UNAVAILABLE');

  return (
    <div className="agent-layout">
      <section className="agent-main">
        <div className="dash-card agent-chat-card">
          <div className="agent-chat-header">
            <div className="agent-ident">
              <div className="agent-avatar-wrap">
                <AgentOrb color={active.color} size="small" speaking={busy} />
              </div>
              <div>
                <div className="agent-title">
                  {active.name}
                  <span className={`connection-dot ${ready ? 'on' : 'off'}`} />
                </div>
                <div className="agent-subtitle">
                  {active.kind} <i /> {statusLabel}
                  {isLocalChat && selectedModel && (
                    <>
                      {' '}
                      <i /> {selectedModel.replace('@cf/meta/', '').replace('@cf/', '')}
                    </>
                  )}
                </div>
              </div>
            </div>
            {isLocalChat && (
              <div className="agent-header-actions">
                <div className="engine-switch" role="group" aria-label="AI provider">
                  <button
                    type="button"
                    className={effectiveEngine === 'cloudflare' ? 'active' : ''}
                    onClick={() => switchEngine('cloudflare')}
                    title={cloudAvailable ? 'Cloudflare Workers AI ready' : (status?.cloudflare?.error || 'Cloud AI')}
                  >
                    <Cloud size={12} /> Cloud AI
                  </button>
                  <button
                    type="button"
                    className={effectiveEngine === 'ollama' ? 'active' : ''}
                    onClick={() => switchEngine('ollama')}
                    title={ollamaAvailable ? 'Local Ollama ready' : 'Local Ollama offline'}
                  >
                    <Cpu size={12} /> Local Ollama
                  </button>
                </div>
                {availableModels.length > 0 && (
                  <label className="orchestration-mode">
                    <span>MODEL</span>
                    <select
                      value={selectedModel}
                      onChange={(event) => setSelectedModel(event.target.value)}
                      aria-label="Model selection"
                    >
                      {availableModels.map((modelName) => (
                        <option key={modelName} value={modelName}>
                          {modelName.replace('@cf/meta/', '').replace('@cf/', '')}
                        </option>
                      ))}
                    </select>
                  </label>
                )}
                <label className="orchestration-mode">
                  <span>MODE</span>
                  <select value={mode} onChange={(event) => setMode(event.target.value)} aria-label="Assistant mode">
                    <option value="auto">Auto</option>
                    <option value="expert">Expert · review</option>
                  </select>
                </label>
                <button
                  type="button"
                  className="new-agent-chat"
                  onClick={() => {
                    stopRequest();
                    setConversationId('');
                    setMessages([]);
                    setPrompt('');
                    setError('');
                    window.localStorage.removeItem('cc-agent-conversation');
                  }}
                >
                  New chat
                </button>
              </div>
            )}
          </div>

          <div className="chat-scroll">
            {messages.length === 0 ? (
              <div className="chat-welcome">
                <AgentOrb color={active.color} size="large" speaking={busy} />
                <div className="dash-eyebrow">YOUR PERSONAL AI WORKSPACE</div>
                <h2>
                  {provider === 'starvector'
                    ? 'Give your image a vector form.'
                    : provider === 'whisper'
                      ? 'Turn speech into text.'
                      : provider === 'sksi'
                        ? 'Ask SKSI about your next step.'
                        : 'One assistant. Cloud or Local AI.'}
                </h2>
                <p>{active.description}</p>
                {isLocalChat && status && !ready && engineInfo.error && (
                  <div className="provider-inline-note">{engineInfo.error}</div>
                )}
                {active.prompts.length > 0 && (
                  <div className="prompt-chips">
                    {active.prompts.map((suggestion) => (
                      <button key={suggestion} type="button" onClick={() => send(suggestion)}>
                        {suggestion}
                        <span>↗</span>
                      </button>
                    ))}
                  </div>
                )}
              </div>
            ) : (
              <div className="message-list" aria-live="polite">
                {messages.map((message, index) => (
                  <div key={index} className={`chat-message ${message.role}`}>
                    <div className="message-avatar">{message.role === 'user' ? 'S' : <active.icon size={14} />}</div>
                    <div className="message-bubble">
                      {message.image && <img className="chat-image-preview" src={message.image} alt="Uploaded image" />}
                      {message.content ? (
                        <span>
                          {renderAnswer(message.content)}
                          {busy && index === messages.length - 1 && <i className="typing-caret" />}
                        </span>
                      ) : busy && index === messages.length - 1 ? (
                        <span className="thinking-dots">
                          Streaming via {effectiveEngine === 'cloudflare' ? 'Cloud AI' : 'Local Ollama'}… {elapsedSec > 0 ? `${elapsedSec}s` : ''}
                        </span>
                      ) : null}
                      {message.svg && (
                        <div className="svg-result">
                          <img src={`data:image/svg+xml;charset=utf-8,${encodeURIComponent(message.svg)}`} alt="Generated vector preview" />
                          <a
                            href={`data:image/svg+xml;charset=utf-8,${encodeURIComponent(message.svg)}`}
                            download={`${(message.filename || 'image').replace(/\.[^.]+$/, '')}.svg`}
                          >
                            <Download size={13} />
                            Download SVG
                          </a>
                        </div>
                      )}
                      {message.role === 'assistant' && message.engine && message.engine !== 'system_clock' && (
                        <small className="tool-usage">
                          {message.engine === 'cloudflare' ? 'Cloud AI' : 'Local Ollama'}
                          {message.model ? ` · ${message.model.replace('@cf/meta/', '').replace('@cf/', '')}` : ''}
                        </small>
                      )}
                      {message.fallback_reason && (
                        <small className="tool-usage">{message.fallback_reason}</small>
                      )}
                      {message.tools_called?.length > 0 && (
                        <small className="tool-usage">
                          {message.tools_called.some((tool) => tool.startsWith('browser_') || tool === 'live_web_search')
                            ? 'Live web sources checked.'
                            : 'Specialist sources checked.'}
                        </small>
                      )}
                      {message.collaboration?.used && (
                        <small className="tool-usage">
                          {message.collaboration.review_completed
                            ? 'Reviewed for accuracy.'
                            : 'Second review was unavailable; showing the first response.'}
                        </small>
                      )}
                      {message.research?.status && (
                        <small className="tool-usage">
                          {message.research.status === 'passed'
                            ? `Live sources checked (${message.research.sources}).`
                            : 'Live source verification was insufficient.'}
                        </small>
                      )}
                    </div>
                  </div>
                ))}
                <div ref={bottom} />
              </div>
            )}
          </div>

          {error && (
            <div className="agent-error" role="alert">
              <CircleAlert size={15} />
              <span style={{ flex: 1 }}>{error}</span>
              {lastFailedText && (
                <button type="button" className="agent-retry-btn" onClick={() => send(lastFailedText)}>
                  <RotateCcw size={12} /> Retry
                </button>
              )}
            </div>
          )}
          <form
            className="chat-composer"
            onSubmit={(event) => {
              event.preventDefault();
              send();
            }}
          >
            {provider === 'starvector' && (
              <div className="image-upload-control">
                <input
                  ref={imageInput}
                  type="file"
                  accept="image/png,image/jpeg,image/webp,image/bmp"
                  hidden
                  onChange={(event) => {
                    const file = event.target.files?.[0];
                    if (!file) return;
                    setError('');
                    if (file.size > 12 * 1024 * 1024) {
                      setError('Images must be 12 MB or smaller.');
                      event.target.value = '';
                      return;
                    }
                    setImageFile(file);
                    setImagePreview((current) => {
                      if (current.startsWith('blob:')) URL.revokeObjectURL(current);
                      return URL.createObjectURL(file);
                    });
                  }}
                />
                {imagePreview ? (
                  <div className="image-upload-selected">
                    <img src={imagePreview} alt="Selected image preview" />
                    <span>{imageFile?.name}</span>
                    <button
                      type="button"
                      aria-label="Remove selected image"
                      onClick={() => {
                        setImageFile(null);
                        setImagePreview((current) => {
                          if (current.startsWith('blob:')) URL.revokeObjectURL(current);
                          return '';
                        });
                        if (imageInput.current) imageInput.current.value = '';
                      }}
                    >
                      <X size={14} />
                    </button>
                  </div>
                ) : (
                  <button type="button" className="image-upload-button" onClick={() => imageInput.current?.click()}>
                    <Upload size={14} />
                    Choose an image <small>PNG, JPG, WebP, BMP · up to 12 MB</small>
                  </button>
                )}
              </div>
            )}
            {provider === 'whisper' && (
              <div className="image-upload-control">
                <input
                  ref={audioInput}
                  type="file"
                  accept="audio/wav,audio/mpeg,audio/mp4,audio/webm,audio/ogg,audio/flac,audio/aac,.mp3,.m4a,.mp4,.mpeg,.mpga"
                  hidden
                  onChange={(event) => {
                    const file = event.target.files?.[0];
                    if (!file) return;
                    setError('');
                    if (file.size > 25 * 1024 * 1024) {
                      setError('Audio files must be 25 MB or smaller.');
                      event.target.value = '';
                      return;
                    }
                    setAudioFile(file);
                  }}
                />
                {audioFile ? (
                  <div className="audio-upload-selected">
                    <Mic size={15} />
                    <span>{audioFile.name}</span>
                    <button
                      type="button"
                      aria-label="Remove selected audio"
                      onClick={() => {
                        setAudioFile(null);
                        if (audioInput.current) audioInput.current.value = '';
                      }}
                    >
                      <X size={14} />
                    </button>
                  </div>
                ) : (
                  <button type="button" className="image-upload-button" onClick={() => audioInput.current?.click()}>
                    <Upload size={14} />
                    Choose audio <small>MP3, M4A, WAV, WebM, OGG, FLAC · up to 25 MB</small>
                  </button>
                )}
                <small className="audio-privacy-note">Audio is sent to Hugging Face for transcription.</small>
              </div>
            )}
            <textarea
              value={prompt}
              onChange={(event) => setPrompt(event.target.value)}
              onKeyDown={(event) => {
                if (event.key === 'Enter' && !event.shiftKey) {
                  event.preventDefault();
                  send();
                }
              }}
              placeholder={
                provider === 'starvector'
                  ? 'Optional: describe how you want the vector to look'
                  : provider === 'whisper'
                    ? 'Optional note (transcription does not need a prompt)'
                    : `Ask ${active.name} via ${effectiveEngine === 'cloudflare' ? 'Cloud AI' : 'Local Ollama'}…`
              }
              rows={1}
            />
            <div className="composer-foot">
              <span>
                <ShieldCheck size={13} />
                {provider === 'starvector'
                  ? ready
                    ? 'Local image converter is ready.'
                    : 'ComfyUI with StarVector is required.'
                  : provider === 'whisper'
                    ? ready
                      ? 'Hugging Face transcription is ready.'
                      : 'Configure HF_TOKEN with Inference Providers access.'
                    : effectiveEngine === 'cloudflare'
                      ? 'Cloud AI streaming · No user API key needed · Live web grounding when needed.'
                      : mode === 'expert'
                        ? 'Local Ollama · Second-model accuracy review enabled.'
                        : 'Local Ollama (<=8B GPU) · MCP browser & YouTube tools.'}
              </span>
              {busy ? (
                <button type="button" className="agent-stop-btn" onClick={stopRequest} aria-label="Stop response">
                  <Square size={12} />
                </button>
              ) : (
                <button
                  type="submit"
                  disabled={provider === 'starvector' ? !imageFile : provider === 'whisper' ? !audioFile : !prompt.trim()}
                  aria-label={provider === 'starvector' ? 'Convert image to SVG' : provider === 'whisper' ? 'Transcribe audio' : 'Send message'}
                >
                  <Send size={16} />
                </button>
              )}
            </div>
          </form>
        </div>
      </section>

      <aside className="agent-rail">
        <div className="dash-card provider-card">
          <div className="dash-eyebrow">YOUR AI TEAM</div>
          <h3>Pick an agent.</h3>
          <p>Different minds, different strengths.</p>
          <div className="provider-list">
            {providers
              .filter((item) => item.id !== 'sksi')
              .map((item) => {
                const Icon = item.icon;
                const isReady =
                  item.id === 'carriercompass'
                    ? cloudAvailable || ollamaAvailable
                    : item.id === 'starvector'
                      ? status?.starvector?.ready
                      : item.id === 'whisper'
                        ? status?.whisper?.available
                        : false;
                return (
                  <button
                    key={item.id}
                    type="button"
                    className={`provider-row ${provider === item.id ? 'active' : ''}`}
                    onClick={() => {
                      setProvider(item.id);
                      setError('');
                    }}
                  >
                    <span className={`provider-icon ${item.color}`}>
                      <Icon size={17} />
                    </span>
                    <span className="provider-label">
                      <b>{item.name}</b>
                      <small>{item.kind}</small>
                    </span>
                    <span className={`provider-state ${isReady ? 'ready' : ''}`}>
                      {status === null && item.id === 'carriercompass' ? '…' : isReady ? 'Ready' : 'Offline'}
                    </span>
                  </button>
                );
              })}
          </div>
          <div className="provider-status-grid">
            <div>
              <span>Cloud AI</span>
              <b className={cloudAvailable ? 'ready' : ''}>{cloudAvailable ? 'Online' : (status?.cloudflare?.configured ? 'Unavailable' : 'Not configured')}</b>
            </div>
            <div>
              <span>Local Ollama</span>
              <b className={ollamaAvailable ? 'ready' : ''}>{ollamaAvailable ? 'Online' : 'Offline'}</b>
            </div>
          </div>
          <div className="provider-hint">
            <ShieldCheck size={14} />
            <span>Switch cleanly between Cloud AI and your local Ollama models.</span>
          </div>
        </div>
        <div className={`sksi-mini ${provider === 'sksi' ? 'active' : ''}`}>
          <div className="mini-spark">
            <GraduationCap size={17} />
          </div>
          <div>
            <b>Ask SKSI</b>
            <p>Thoughtful support for your next step.</p>
          </div>
          <button
            type="button"
            onClick={() => {
              setProvider('sksi');
              setError('');
            }}
          >
            {provider === 'sksi' ? 'Active' : 'Open ↗'}
          </button>
        </div>
        {(!isLocalBrowserHost() || (!cloudAvailable && !ollamaAvailable)) && status !== null && (
          <div className="dash-card backend-connect-card">
            <div className="dash-eyebrow">BACKEND BRIDGE</div>
            <b>{cloudAvailable || ollamaAvailable ? 'Backend connected' : 'Connect Backend API'}</b>
            <p>
              {cloudAvailable || ollamaAvailable
                ? `Connected via ${activeBackend}.`
                : 'Connect your public FastAPI backend (Cloud AI) or local FastAPI (Ollama):'}
            </p>
            <form
              className="backend-connect-form"
              onSubmit={(event) => {
                event.preventDefault();
                setSavedBackendUrl(backendUrlInput);
                setError('');
                refreshStatus(true);
              }}
            >
              <input
                type="url"
                value={backendUrlInput}
                onChange={(event) => setBackendUrlInput(event.target.value)}
                placeholder="http://127.0.0.1:8000"
                aria-label="Backend API URL"
              />
              <button type="submit">Connect</button>
            </form>
          </div>
        )}
      </aside>
    </div>
  );
}
