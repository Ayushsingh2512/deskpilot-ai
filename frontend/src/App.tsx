import { Assistant, GlassOrb } from "./Assistant";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  ArrowRight, ArrowUp, BookOpen, CalendarDays, Check, ChevronDown, ChevronRight, CircleHelp,
  AudioLines, Copy, Headphones, History, LogOut, Menu, MessageSquare, Mic, MicOff,
  Moon, PanelLeftClose, Plus, Search, ShieldCheck, Square, Sun, Ticket as TicketIcon,
  RotateCcw, Volume2, Wifi, X,
} from "lucide-react";
import { useEffect, useRef, useState, type FormEvent } from "react";
import { api, ApiError } from "./api";
import { Button, Input } from "./components/ui";
import { useVoice } from "./speech";
import type { Answer, Channel, Citation, Policy, Profile, Ticket, TicketDraft } from "./types";

const suggestions = [
  { question: "What is the annual leave policy?", icon: BookOpen },
  { question: "How many leave days do I have left?", icon: CalendarDays },
  { question: "What is the VPN access procedure?", icon: Wifi },
];

type Page = "chat" | "tickets" | "policies";
type Turn = { question: string; response: Answer; channel: Channel };
type Conversation = { id?: string; title: string; turns: Turn[] };
const emptyConversation = (): Conversation => ({ title: "New conversation", turns: [] });

function Logo({ small = false }: { small?: boolean }) {
  return <span className={small ? "logo logo-small" : "logo"} aria-hidden="true"><AudioLines size={small ? 17 : 21} strokeWidth={2.4} /></span>;
}

function message(error: unknown) {
  return error instanceof Error ? error.message : "Something went wrong. Please try again.";
}

export function App() {
  const client = useQueryClient();
  const session = useQuery({ queryKey: ["session"], queryFn: api.session });
  const [dark, setDark] = useState(() => localStorage.getItem("deskpilot-theme") === "dark");
  useEffect(() => {
    document.documentElement.dataset.theme = dark ? "dark" : "light";
    localStorage.setItem("deskpilot-theme", dark ? "dark" : "light");
  }, [dark]);

  if (session.isPending) return <div className="load-screen" role="status"><Logo /> Connecting to DeskPilot AI…</div>;
  if (!session.data) return <Login dark={dark} toggleTheme={() => setDark(!dark)}
    connectionError={!session.error || (session.error instanceof ApiError && session.error.status === 401) ? "" : message(session.error)}
    onLogin={profile => client.setQueryData(["session"], profile)} />;
  return <Workspace key={session.data.employee_id} profile={session.data} dark={dark}
    toggleTheme={() => setDark(!dark)} onLogout={() => {
      client.removeQueries({ predicate: query => query.queryKey[0] !== "session" });
      client.setQueryData(["session"], null);
    }} />;
}

function ThemeButton({ dark, toggleTheme }: { dark: boolean; toggleTheme: () => void }) {
  return <Button variant="ghost" size="icon" aria-label={dark ? "Use light theme" : "Use dark theme"} onClick={toggleTheme}>
    {dark ? <Sun size={18} /> : <Moon size={18} />}
  </Button>;
}

function Login({ onLogin, connectionError, dark, toggleTheme }: {
  onLogin: (profile: Profile) => void; connectionError: string; dark: boolean; toggleTheme: () => void;
}) {
  const [employee, setEmployee] = useState("");
  const [password, setPassword] = useState("");
  const login = useMutation({ mutationFn: () => api.login(employee.trim().toUpperCase(), password), onSuccess: onLogin });
  function submit(event: FormEvent) { event.preventDefault(); login.mutate(); }

  return <div className="login-shell">
    <header className="login-top"><div className="brand"><Logo /><span>DeskPilot <b>AI</b><small>NovaTech Solutions</small></span></div>
      <ThemeButton dark={dark} toggleTheme={toggleTheme} /></header>
    <main className="login-content">
      <section className="login-intro">
        <div className="login-scene" aria-hidden="true">
          <div className="orbit" />
          <GlassOrb mode={login.isPending ? "Thinking" : "Idle"} />
          <div className="orbit orbit-front" />
          <span className="satellite library"><BookOpen /></span>
          <span className="satellite support"><Headphones /></span>
          <span className="satellite ticket"><TicketIcon /></span>
        </div>
        <h1>Workday support,<br /><span>one question away.</span></h1>
        <p>Ask by voice or text about HR policies, your employee records, and IT support.</p>
      </section>
      <section className="login-card">
        <h2>Sign in to DeskPilot</h2>
        <p>Use your NovaTech demo employee account.</p>
        <form onSubmit={submit}>
          <label htmlFor="employee">Employee ID</label>
          <Input id="employee" value={employee} onChange={e => setEmployee(e.target.value)}
            autoComplete="username" required maxLength={4} placeholder="E102" />
          <label htmlFor="password">Password</label>
          <Input id="password" value={password} onChange={e => setPassword(e.target.value)}
            type="password" autoComplete="current-password" maxLength={160} required placeholder="Enter your password" />
          {(login.error || connectionError) && <p className="error" role="alert">{login.error ? message(login.error) : connectionError}</p>}
          <Button type="submit" variant="primary" disabled={login.isPending}>
            {login.isPending ? "Signing in…" : "Sign in"} <ArrowRight size={17} />
          </Button>
        </form>
        <div className="demo-access">
          <div className="demo-label"><CircleHelp size={16} /> Demo access</div>
          {import.meta.env.VITE_DEPLOYMENT_MODE === "true" ? <>
            <div><button type="button" onClick={() => { setEmployee("E102"); setPassword(""); }}>Use E102</button>
              <button type="button" onClick={() => { setEmployee("E117"); setPassword(""); }}>Use E117</button></div>
            <small>Enter the demo password supplied by the reviewer instructions.</small>
          </> : <>
            <div><button type="button" onClick={() => { setEmployee("E102"); setPassword("NovaDemo102!"); }}>Use E102</button>
              <button type="button" onClick={() => { setEmployee("E117"); setPassword("NovaDemo117!"); }}>Use E117</button></div>
            <small>Choose an account to fill in both fields.</small>
          </>}
        </div>
      </section>
    </main>
    <footer className="login-footer">DeskPilot AI <span>·</span> Fictional NovaTech Solutions workspace</footer>
  </div>;
}

function Workspace({ profile, dark, toggleTheme, onLogout }: {
  profile: Profile; dark: boolean; toggleTheme: () => void; onLogout: () => void;
}) {
  const client = useQueryClient();
  const [page, setPage] = useState<Page>("chat");
  const [open, setOpen] = useState(() => window.innerWidth >= 768);
  const [history, setHistory] = useState<Conversation[]>([emptyConversation()]);
  const [active, setActive] = useState(0);
  const [value, setValue] = useState("");
  const [channel, setChannel] = useState<Channel>("text");
  const [pending, setPending] = useState("");
  const [error, setError] = useState("");
  const [copied, setCopied] = useState("");
  const [policyId, setPolicyId] = useState("");
  const [lastSpoken, setLastSpoken] = useState("");
  const timeline = useRef<HTMLDivElement>(null);
  const composerInput = useRef<HTMLTextAreaElement>(null);
  const sending = useRef(false);
  const voice = useVoice(text => { setValue(text); setChannel("voice"); });
  const conversation = history[active];
  const logout = useMutation({
    mutationFn: api.logout,
    onSuccess: () => { voice.stop(); onLogout(); },
    onError: reason => setError(message(reason)),
  });

  useEffect(() => {
    const region = timeline.current;
    if (!region) return;
    const lastTurn = region.querySelector(".turn:last-child");
    region.scrollTop = lastTurn
      ? region.scrollTop + lastTurn.getBoundingClientRect().top - region.getBoundingClientRect().top - 12
      : 0;
  }, [conversation.turns.length, pending, page, active]);

  useEffect(() => {
    if (voice.error && page === "chat") composerInput.current?.focus();
  }, [voice.error, page]);

  function select(next: Page) {
    if (next !== "chat") voice.stop();
    setPage(next);
    if (window.innerWidth < 768) setOpen(false);
  }

  function newChat() {
    voice.stop();
    setValue("");
    setError("");
    setChannel("text");
    setActive(history.length);
    setHistory([...history, emptyConversation()]);
    select("chat");
  }

  async function send(text: string, source: Channel = "text", draft?: TicketDraft, draftId?: string) {
    const question = text.trim();
    if (!question || sending.current) return;
    sending.current = true;
    voice.stop();
    setError("");
    setValue("");
    setPending(question);
    try {
      const response = draft ? await api.chat(question, conversation.id, source, draft, draftId)
        : await api.chat(question, conversation.id, source);
      setHistory(current => current.map((entry, index) => index === active ? {
        id: response.conversation_id,
        title: entry.turns.length ? entry.title : question.slice(0, 44),
        turns: [...entry.turns, { question, response, channel: source }],
      } : entry));
      if (source === "voice") {
        setLastSpoken(response.conversation_id + conversation.turns.length);
        voice.speak(response.answer);
      }
      if (response.tools.includes("create_ticket")) void client.invalidateQueries({ queryKey: ["tickets"] });
      setChannel("text");
    } catch (reason) {
      setError(message(reason));
      if (!draft) {
        setValue(current => current || question);
        setChannel(source);
      }
      if (reason instanceof ApiError && reason.status === 401) onLogout();
    } finally {
      sending.current = false;
      setPending("");
    }
  }

  async function copy(answer: string, id: string) {
    try {
      await navigator.clipboard.writeText(answer);
      setCopied(id);
    } catch {
      setError("Clipboard access failed. You can select and copy the answer manually.");
    }
  }

  return <div className={open ? "workspace sidebar-open" : "workspace"}>
    {open && <button className="mobile-overlay" aria-label="Close navigation" onClick={() => setOpen(false)} />}
    <aside className="sidebar" aria-label="Workspace navigation" inert={!open}>
      <div className="sidebar-top">
        <div className="brand"><Logo /><span>DeskPilot <b>AI</b><small>NovaTech Solutions</small></span></div>
        <Button variant="ghost" size="icon" aria-label="Collapse sidebar" onClick={() => setOpen(false)}><PanelLeftClose size={17} /></Button>
      </div>
      <Button className="new-chat" variant="primary" onClick={newChat} disabled={Boolean(pending)}><Plus size={17} /> New conversation</Button>
      <nav className="navigation">
        <h2>Workspace</h2>
        <button className={page === "chat" ? "selected" : ""} onClick={() => select("chat")}><MessageSquare size={18} /> Assistant</button>
        <button className={page === "tickets" ? "selected" : ""} onClick={() => select("tickets")}><TicketIcon size={18} /> My tickets</button>
        <button className={page === "policies" ? "selected" : ""} onClick={() => { setPolicyId(""); select("policies"); }}><BookOpen size={18} /> Policy library</button>
        <h2 className="history-title">Conversations</h2>
        <div className="history">
          {history.map((entry, index) => <button key={index} disabled={Boolean(pending)}
            className={page === "chat" && index === active ? "current" : ""}
            onClick={() => { voice.stop(); setActive(index); setValue(""); setChannel("text"); setError(""); select("chat"); }}>
            <History size={15} /><span>{entry.title}</span>
          </button>)}
        </div>
      </nav>
      <div className="profile">
        <div className="avatar">{profile.employee_id.slice(-2)}</div>
        <div><strong>{profile.employee_id}</strong><small>Demo employee</small></div>
        <Button variant="ghost" size="icon" aria-label="Sign out" onClick={() => logout.mutate()} disabled={logout.isPending}><LogOut size={17} /></Button>
      </div>
    </aside>
    <main className="main">
      <header className="main-header">
        <div className="page-name">
          {!open && <Button variant="ghost" size="icon" aria-label="Open sidebar" onClick={() => setOpen(true)}><Menu size={20} /></Button>}
          {page === "chat" ? <MessageSquare size={17} /> : page === "tickets" ? <TicketIcon size={17} /> : <BookOpen size={17} />}
          <span>{page === "chat" ? "Assistant" : page === "tickets" ? "My tickets" : "Policy library"}</span>
        </div>
        <div className="header-actions"><span className="private-label"><ShieldCheck size={15} /> Employee workspace</span>
          <ThemeButton dark={dark} toggleTheme={toggleTheme} /></div>
      </header>
      {page === "policies" && <PolicyLibrary selected={policyId} setSelected={setPolicyId} />}
      {page === "tickets" && <Tickets employee={profile.employee_id} />}
      {page !== "chat" && (voice.talking || voice.preparing) && <Button className="floating-stop" onClick={voice.stop}><Square size={13} /> Stop speaking</Button>}
      {page !== "chat" && error && <p className="error page-error" role="alert">{error}</p>}
      {page === "chat" && <div className="desk">
        <Assistant mode={pending || voice.preparing ? "Thinking" : voice.talking ? "Speaking" : voice.recording ? "Listening" : "Idle"}
          stop={voice.stop} preparing={voice.preparing && !pending} />
        <section className="chat" aria-label="Conversation">
        <div className="timeline" ref={timeline}>
          {!conversation.turns.length && !pending ? <div className="welcome">
            <h1>How can I help you today?</h1>
            <p>Choose a question below to edit and send, or use the microphone.</p>
          </div> : <div className="turns" aria-live="polite">
            {conversation.turns.map(({ question, response, channel: source }, index) => {
              const id = (conversation.id || "") + index;
              return <div className="turn" key={id}>
                <div className="question">{source === "voice" && <Mic size={15} aria-label="Voice question" />}<span>{question}</span></div>
                <div className="answer">
                  <Logo small />
                  <div className="answer-body">
                    <strong className="answer-name">DeskPilot AI</strong>
                    <p className="answer-text">{response.answer}</p>
                    {(response.employee_record || (response.status === "answered" && response.tools.some(tool => tool.startsWith("get_") || tool === "list_my_tickets"))) && <p className="record-source"><ShieldCheck size={14} /> Employee data: demo employee record ({profile.employee_id}) via MCP</p>}
                    {response.citations.length > 0 && <div className="citations"><h3><BookOpen size={15} /> Sources ({response.citations.length})</h3>
                      {response.citations.map(cite => <CitationCard key={cite.chunk_id} value={cite} openPolicy={() => { if (cite.document_id) { setPolicyId(cite.document_id); select("policies"); } }} />)}
                    </div>}
                    {response.ticket_offer && index === conversation.turns.length - 1 && <div className="inline-actions">
                      <Button disabled={Boolean(pending)} onClick={() => void send("Create IT ticket")}><TicketIcon size={16} /> Create IT ticket</Button>
                    </div>}
                    {response.ticket_draft && response.draft_id && index === conversation.turns.length - 1 &&
                      <TicketDraftEditor initial={response.ticket_draft} busy={Boolean(pending)}
                        confirm={draft => void send("Confirm ticket", "text", draft, response.draft_id!)}
                        cancel={() => void send("Cancel ticket")} />}
                    {response.status === "pending" && !response.ticket_draft && index === conversation.turns.length - 1 &&
                      <div className="inline-actions">
                        <Button variant="primary" disabled={Boolean(pending)} onClick={() => void send("Confirm ticket")}><Check size={16} /> Confirm ticket</Button>
                        <Button disabled={Boolean(pending)} onClick={() => void send("Cancel ticket")}>Cancel</Button>
                      </div>}
                    <div className="answer-actions">
                      <Button variant="ghost" size="icon" aria-label="Copy answer" onClick={() => void copy(response.answer, id)}>
                        {copied === id ? <Check size={16} /> : <Copy size={16} />}
                      </Button>
                      <Button variant="ghost" disabled={Boolean(pending)}
                        aria-label={lastSpoken === id ? "Replay answer" : "Speak answer"}
                        onClick={() => { setLastSpoken(id); voice.speak(response.answer); }}>
                        {lastSpoken === id ? <><RotateCcw size={15} /> Replay</> : <><Volume2 size={17} /> Read aloud</>}
                      </Button>
                    </div>
                    <details className="activity"><summary><ChevronRight size={14} /> Activity</summary>
                      <ul>{response.activity.map(item => <li key={item}>{item}</li>)}</ul>
                    </details>
                  </div>
                </div>
              </div>;
            })}
            {pending && <div className="turn"><div className="question">{pending}</div>
              <div className="answer" role="status"><Logo small /><div className="answer-body loading"><span className="pulse" /> Processing your question…</div></div>
            </div>}
          </div>}
        </div>
        <div className="composer-wrap">
          {!conversation.turns.length && !pending && <div className="starter-questions" role="group" aria-label="Starter questions">
            <p>Try a question</p>
            {suggestions.map(({ question, icon: Icon }) => <button type="button" key={question}
              aria-label={"Use question: " + question}
              onClick={() => { voice.stop(); setError(""); setChannel("text"); setValue(question); composerInput.current?.focus(); }}>
              <Icon size={16} /><span>{question}</span><ArrowRight size={15} />
            </button>)}
          </div>}
          {(voice.error || error) && <p className="error" role="alert">{error || voice.error}</p>}
          {channel === "voice" && value && <label className="voice-state" htmlFor="question">
            <Mic size={14} /> Voice transcript · Review before sending
          </label>}
          <form className="composer" onSubmit={event => { event.preventDefault(); void send(value, channel); }}>
            <textarea ref={composerInput} id="question" aria-label="Ask DeskPilot" rows={2} maxLength={1600} placeholder="Ask DeskPilot a question…"
              value={value}
              onChange={event => { setValue(event.target.value); if (!event.target.value) setChannel("text"); }}
              onKeyDown={event => {
                if (event.key === "Enter" && !event.shiftKey && !event.nativeEvent.isComposing) {
                  event.preventDefault();
                  void send(value, channel);
                }
              }} />
            <Button size="icon" variant="ghost" aria-label={voice.recording ? "Stop microphone" : "Use microphone"}
              className={voice.recording ? "recording" : ""} aria-pressed={voice.recording} disabled={Boolean(pending)} onClick={voice.listen}>
              {voice.recording ? <MicOff size={19} /> : <Mic size={19} />}
            </Button>
            <Button size="icon" variant="primary" type="submit" aria-label="Send message" disabled={!value.trim() || Boolean(pending)}><ArrowUp size={20} /></Button>
          </form>
          <p className="composer-note"><ShieldCheck size={14} /> Fictional company data <span>· Shift + Enter for a new line</span></p>
        </div>
        </section>
      </div>}
    </main>
  </div>;
}

export function CitationCard({ value, openPolicy }: { value: Citation; openPolicy: () => void }) {
  const detail = [value.section, value.version && "v" + value.version].filter(Boolean).join(" · ");
  return <details className="citation">
    <summary><BookOpen size={17} /><span><strong>{value.title || value.document_id || value.chunk_id || "Source"}</strong>
      {(value.document_id || detail) && <small>{[value.document_id, detail].filter(Boolean).join(" · ")}</small>}</span><ChevronDown size={16} className="citation-chevron" /></summary>
    <div className="citation-content">
      {value.excerpt ? <blockquote>{value.excerpt}</blockquote> : <p className="citation-note">No excerpt provided.</p>}
      {value.document_id && <Button variant="ghost" onClick={openPolicy}>Open policy <ArrowRight size={15} /></Button>}
    </div>
  </details>;
}

function TicketDraftEditor({ initial, busy, confirm, cancel }: {
  initial: TicketDraft; busy: boolean; confirm: (draft: TicketDraft) => void; cancel: () => void;
}) {
  const [draft, setDraft] = useState(initial);
  const valid = Boolean(draft.title.trim() && draft.description.trim());
  return <form className="ticket-draft" onSubmit={event => { event.preventDefault(); if (valid && !busy) confirm(draft); }}>
    <h3><TicketIcon size={16} /> Review IT ticket</h3>
    <p>Only creates a mock ticket after you confirm. Do not include passwords or personal information.</p>
    <label>Category<select value={draft.category} disabled={busy} onChange={event => setDraft({ ...draft, category: event.target.value as TicketDraft["category"] })}>
      {(["VPN", "Hardware", "Account", "General"] as const).map(category => <option key={category}>{category}</option>)}
    </select></label>
    <label>Title<input value={draft.title} maxLength={120} required disabled={busy} onChange={event => setDraft({ ...draft, title: event.target.value })} /></label>
    <label>Description<textarea value={draft.description} maxLength={600} required rows={3} disabled={busy} onChange={event => setDraft({ ...draft, description: event.target.value })} /></label>
    <div className="inline-actions"><Button type="submit" variant="primary" disabled={busy || !valid}><Check size={16} /> Confirm ticket</Button>
      <Button type="button" disabled={busy} onClick={cancel}>Cancel</Button></div>
  </form>;
}

function Tickets({ employee }: { employee: string }) {
  const query = useQuery({ queryKey: ["tickets", employee], queryFn: api.tickets });
  const [selected, setSelected] = useState<Ticket | null>(null);
  const ticket = query.data?.find(row => row.ticket_id === selected?.ticket_id);
  return <section className="page-content">
    <div className="section-heading"><div className="section-icon"><TicketIcon size={23} /></div>
      <div><h1>My tickets</h1><p>Track and review your IT support requests.</p></div></div>
    {query.isPending && <p role="status" className="state-box">Loading your tickets…</p>}
    {query.error && <div className="state-box error" role="alert">{message(query.error)} <Button onClick={() => void query.refetch()}>Retry</Button></div>}
    {query.data?.length === 0 && <div className="state-box"><TicketIcon size={22} /><p>No support tickets yet.</p><small>Ask the assistant to create a ticket when you need IT help.</small></div>}
    {!!query.data?.length && <div className="list-card">
      {query.data.map(row => <button className="list-row" key={row.ticket_id} onClick={() => setSelected(row)}>
        <TicketIcon size={18} /><span><strong>{row.title}</strong><small>{row.ticket_id} · {row.category} · {new Date(row.created_at).toLocaleDateString()}</small></span>
        <span className="pill">{row.priority}</span><span className={"pill " + (row.status === "closed" ? "closed" : "accent")}>{row.status}</span><ChevronRight size={17} />
      </button>)}
    </div>}
    {ticket && <div className="detail-panel">
      <div className="detail-title"><div><small>{ticket.ticket_id}</small><h2>{ticket.title}</h2></div>
        <Button variant="ghost" size="icon" aria-label="Close ticket details" onClick={() => setSelected(null)}><X size={19} /></Button></div>
      <p>{ticket.description}</p>
      <dl><div><dt>Status</dt><dd>{ticket.status}</dd></div><div><dt>Priority</dt><dd>{ticket.priority}</dd></div>
        <div><dt>Updated</dt><dd>{new Date(ticket.updated_at).toLocaleString()}</dd></div></dl>
    </div>}
  </section>;
}

function PolicyLibrary({ selected, setSelected }: { selected: string; setSelected: (id: string) => void }) {
  const query = useQuery({ queryKey: ["policies"], queryFn: api.policies });
  const [category, setCategory] = useState<"All" | Policy["department"]>("All");
  const [filter, setFilter] = useState("");
  const policy = query.data?.find(document => document.id === selected);
  const visible = query.data?.filter(document =>
    (category === "All" || document.department === category) &&
      [document.title, document.body].some(text => text.toLowerCase().includes(filter.trim().toLowerCase())));
  return <section className="page-content">
    <div className="section-heading"><div className="section-icon"><BookOpen size={23} /></div>
      <div><h1>Policy library</h1><p>Browse fictional NovaTech HR and IT policy documents.</p></div></div>
    {query.isPending && <p role="status" className="state-box">Loading policy documents…</p>}
    {query.error && <div className="state-box error" role="alert">{message(query.error)} <Button onClick={() => void query.refetch()}>Retry</Button></div>}
    {policy ? <article className="detail-panel document">
      <Button variant="ghost" onClick={() => setSelected("")}>← All policies</Button>
      <h2>{policy.title}</h2>
      <div className="document-meta"><span className="pill accent">{policy.department}</span><span>Version {policy.version}</span><span>Effective {policy.effective_date}</span></div>
      {policy.body.split("\n").filter(Boolean).map((line, index) => line.startsWith("## ") ?
        <h3 key={index}>{line.slice(3)}</h3> : <p key={index}>{line}</p>)}
    </article> : query.data && <>
      <div className="filters"><div className="search-box"><Search size={18} /><Input aria-label="Search policies" placeholder="Search policies…" value={filter} onChange={e => setFilter(e.target.value)} /></div>
        <div className="segmented" aria-label="Policy categories">{(["All", "HR", "IT"] as const).map(option =>
          <Button key={option} variant={category === option ? "primary" : "ghost"} aria-pressed={category === option} onClick={() => setCategory(option)}>{option}</Button>)}</div>
      </div>
      {visible?.length ? <div className="list-card">{visible.map(document => <button className="list-row" key={document.id} onClick={() => setSelected(document.id)}>
        <BookOpen size={18} /><span><strong>{document.title}</strong><small>Version {document.version} · {document.effective_date}</small></span>
        <span className="pill accent">{document.department}</span><ChevronRight size={17} />
      </button>)}</div> : <div className="state-box">No matching policies.</div>}
    </>}
  </section>;
}

