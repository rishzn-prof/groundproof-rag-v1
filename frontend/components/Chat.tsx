"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { askStream, fetchStats } from "@/lib/api";
import { EXAMPLES, FRAMEWORKS } from "@/lib/frameworks";
import type { ChatMessage } from "@/lib/types";
import Markdown from "./Markdown";
import Sources from "./Sources";
import Image from "next/image";

const uid = () => Math.random().toString(36).slice(2);

export default function Chat() {
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [input, setInput] = useState("");
  const [framework, setFramework] = useState<string>("owasp-cheatsheets");
  const [busy, setBusy] = useState(false);
  const [activeCite, setActiveCite] = useState<{ msg: string; label: string } | null>(null);
  const [stats, setStats] = useState<number | null>(null);
  const abortRef = useRef<AbortController | null>(null);
  const bottomRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    fetchStats().then((s) => setStats(s?.total_chunks ?? null));
  }, []);

     const threadRef = useRef<HTMLElement>(null);

  useEffect(() => {
    const el = threadRef.current;
    if (!el) return;
    
    // Check if the user is currently near the bottom of the chat
    const isNearBottom = el.scrollHeight - el.scrollTop - el.clientHeight < 150;
    
    // Only auto-scroll if they are near the bottom (or if it's a brand new message)
    if (isNearBottom) {
      bottomRef.current?.scrollIntoView({ behavior: "smooth", block: "end" });
    }
  }, [messages]);

  const patch = useCallback((id: string, update: Partial<ChatMessage> | ((m: ChatMessage) => Partial<ChatMessage>)) => {
    setMessages((prev) => prev.map((m) => (m.id === id ? { ...m, ...(typeof update === "function" ? update(m) : update) } : m)));
  }, []);

  const send = useCallback(
    async (text: string) => {
      const question = text.trim();
      if (!question || busy) return;
      const assistantId = uid();
      setMessages((prev) => [
        ...prev,
        { id: uid(), role: "user", content: question },
        { id: assistantId, role: "assistant", content: "", status: "streaming" },
      ]);
      setInput("");
      setBusy(true);
      abortRef.current = new AbortController();

      try {
        for await (const ev of askStream(question, framework, abortRef.current.signal)) {
          switch (ev.event) {
            case "guardrail":
              patch(assistantId, { guardrail: ev.data });
              break;
            case "sources":
              patch(assistantId, { sources: ev.data.sources });
              break;
            case "token":
              patch(assistantId, (m) => ({ content: m.content + ev.data.text }));
              break;
            case "done":
              patch(assistantId, (m) => ({
                content: ev.data.answer,
                citedLabels: ev.data.cited_labels,
                citationOk: ev.data.citation_ok,
                sources: ev.data.output_blocked ? [] : m.sources,
                status: ev.data.output_blocked ? "blocked" : "done",
              }));
              break;
            case "blocked":
              patch(assistantId, { content: ev.data.answer, guardrail: ev.data.guardrail, status: "blocked" });
              break;
            case "abstained":
              patch(assistantId, { content: ev.data.answer, guardrail: ev.data.guardrail, status: "abstained" });
              break;
            case "error":
              patch(assistantId, { content: ev.data.detail, status: "error" });
              break;
          }
        }
        patch(assistantId, (m) => (m.status === "streaming" ? { status: "done" } : {}));
      } catch (err) {
        if ((err as Error).name !== "AbortError") {
          patch(assistantId, { content: (err as Error).message || "Something went wrong.", status: "error" });
        } else {
          patch(assistantId, { status: "done" });
        }
      } finally {
        setBusy(false);
      }
    },
    [busy, framework, patch],
  );

  const jumpTo = (msgId: string, label: string) => {
    setActiveCite({ msg: msgId, label });
    document.getElementById(`${msgId}-${label}`)?.scrollIntoView({ behavior: "smooth", block: "center" });
    setTimeout(() => setActiveCite(null), 2200);
  };

  return (
    <div className="shell">
      <header className="topbar">
        <div className="brand">
  <Image src="/logo.png" alt="GroundProof Logo" width={32} height={32} className="logo" priority />
  <div>
    <h1>GroundProof</h1>
    <p>Citation-grounded cybersecurity assistant</p>
  </div>
</div>
        <div className="topbar-right">
          {stats !== null && <span className="pill">{stats.toLocaleString()} indexed chunks</span>}
          <span className="pill pill-green">GP injection guardrail on</span>
          <select aria-label="Source filter" value={framework} onChange={(e) => setFramework(e.target.value)}>
            {FRAMEWORKS.map((f) => (
              <option key={f.label} value={f.id ?? ""}>{f.label}</option>
            ))}
          </select>
        </div>
      </header>

      <main className="thread" ref={threadRef}>
        {messages.length === 0 && (
          <div className="empty">
            <h2>Ask about OWASP Cheat Sheets</h2>
            <p>Answers are grounded in indexed OWASP Cheat Sheets. Hybrid search combines semantic and lexical evidence, with source citations and safe abstention.</p>
            <div className="examples">
              {EXAMPLES.map((e) => (
                <button key={e} onClick={() => send(e)}>{e}</button>
              ))}
            </div>
          </div>
        )}

        {messages.map((m) => (
          <article key={m.id} className={`msg ${m.role} ${m.status ?? ""}`}>
            {m.role === "user" ? (
              <p>{m.content}</p>
            ) : (
              <>
                {m.status === "blocked" && <div className="banner banner-block">GP¸ Blocked by prompt-injection guardrail{m.guardrail?.categories?.length ? ` Â· ${m.guardrail.categories.join(", ")}` : ""}</div>}
                {m.status === "abstained" && <div className="banner banner-abstain">No sufficiently relevant evidence found” answer withheld rather than guessed.</div>}
                {m.status === "streaming" && !m.content && <div className="typing"><span /><span /><span /></div>}
                {m.content && (m.status === "blocked" || m.status === "abstained" || m.status === "error" ? <p>{m.content}</p> : <Markdown text={m.content} onCite={(l) => jumpTo(m.id, l)} />)}
                {m.status === "streaming" && m.content && <span className="caret" />}
                {m.status === "done" && m.citationOk === false && m.sources && m.sources.length > 0 && (
                  <div className="banner banner-warn">  This answer has missing or invalid citations  ” verify against the sources below.</div>
                )}
                {m.sources && (
                  <Sources
                    sources={m.sources}
                    cited={m.citedLabels ?? m.sources.map((s) => s.label)}
                    active={activeCite?.msg === m.id ? activeCite.label : null}
                    idPrefix={m.id}
                  />
                )}
              </>
            )}
          </article>
        ))}
        <div ref={bottomRef} />
      </main>

      <form
        className="composer"
        onSubmit={(e) => {
          e.preventDefault();
          void send(input);
        }}
      >
        <textarea
          value={input}
          onChange={(e) => setInput(e.target.value)}
          onKeyDown={(e) => {
            if (e.key === "Enter" && !e.shiftKey) {
              e.preventDefault();
              void send(input);
            }
          }}
          placeholder="Ask a cybersecurity question... (Shift+Enter for a new line)"
          rows={1}
          maxLength={2000}
        />
        {busy ? (
          <button type="button" onClick={() => abortRef.current?.abort()}>Stop</button>
        ) : (
          <button type="submit" disabled={!input.trim()}>Ask</button>
        )}
      </form>
    </div>
  );
}
