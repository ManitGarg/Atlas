import { useState } from "react";
import type { FormEvent } from "react";
import { Send, Sparkles, Trash2 } from "lucide-react";
import { EmptyState, ErrorBanner, PageHeader } from "../components/Ui";
import { apiFetch, ApiError } from "../lib/api";
import type { AIChatResponse } from "../types/api";

interface ChatMessage {
  role: "user" | "assistant";
  text: string;
}

export function AIAssistantPage() {
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [input, setInput] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const handleSend = async (e: FormEvent) => {
    e.preventDefault();
    const prompt = input.trim();
    if (!prompt || busy) return;
    setError(null);
    setInput("");
    setMessages((prev) => [...prev, { role: "user", text: prompt }]);
    setBusy(true);
    try {
      const resp = await apiFetch<AIChatResponse>("/api/v1/ai/chat", {
        method: "POST",
        body: JSON.stringify({ message: prompt }),
      });
      setMessages((prev) => [...prev, { role: "assistant", text: resp.reply }]);
    } catch (err) {
      setError(
        err instanceof ApiError
          ? err.message
          : "Unable to reach AI Assistant right now."
      );
    } finally {
      setBusy(false);
    }
  };

  return (
    <div>
      <PageHeader
        title="AI Assistant"
        subtitle="Context-aware guidance grounded in your assignments, exams, weak topics, notes, and finances."
        action={
          <button
            className="btn btn-secondary btn-sm"
            onClick={() => {
              setMessages([]);
              setError(null);
            }}
            disabled={messages.length === 0}
          >
            <Trash2 size={14} /> Clear chat
          </button>
        }
      />

      <ErrorBanner message={error} />

      <div className="card chat-shell">
        <div className="chat-messages">
          {messages.length === 0 ? (
            <EmptyState message="Ask about your upcoming deadlines, weak topics, study plan, or monthly budget." />
          ) : (
            messages.map((m, idx) => (
              <div key={idx} className={`chat-bubble ${m.role}`}>
                {m.role === "assistant" && (
                  <div className="row" style={{ gap: 6, marginBottom: 4, fontSize: 12, fontWeight: 600, color: "var(--primary)" }}>
                    <Sparkles size={13} /> ATLAS AI
                  </div>
                )}
                {m.text}
              </div>
            ))
          )}
          {busy && (
            <div className="chat-bubble assistant" style={{ color: "var(--text-muted)" }}>
              Thinking with your ATLAS context...
            </div>
          )}
        </div>

        <form className="chat-input-bar" onSubmit={handleSend}>
          <input
            className="input"
            placeholder="e.g. What should I study this week based on my weak topics and upcoming exams?"
            value={input}
            onChange={(e) => setInput(e.target.value)}
            disabled={busy}
          />
          <button className="btn btn-primary" type="submit" disabled={busy || !input.trim()}>
            <Send size={15} /> Send
          </button>
        </form>
      </div>
    </div>
  );
}
