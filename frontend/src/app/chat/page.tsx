"use client";

import { KeyboardEvent, useEffect, useRef, useState } from "react";
import { useRouter } from "next/navigation";
import { AlertTriangle, Bot, CheckCircle2, Loader2, Send, Sparkles, User as UserIcon, Wrench } from "lucide-react";
import { ApiError, getConversationHistory, sendChatMessage } from "@/lib/api";
import { clearAuthToken, getAuthToken, getSavedConversationId, setSavedConversationId } from "@/lib/auth";
import type { AgentAction } from "@/types/api";

interface ChatMessage {
  role: "user" | "assistant";
  content: string;
  actions?: AgentAction[];
  requiresConfirmation?: boolean;
  confirmationType?: "normal" | "high_value" | null;
}

export default function ChatPage() {
  const router = useRouter();
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [conversationId, setConversationId] = useState<number | null>(() => getSavedConversationId());
  const [input, setInput] = useState("");
  const [sending, setSending] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [failedMessage, setFailedMessage] = useState<string | null>(null);
  const bottomRef = useRef<HTMLDivElement | null>(null);

  useEffect(() => {
    if (!getAuthToken()) {
      router.replace("/login");
      return;
    }
    const savedId = getSavedConversationId();
    if (!savedId) return;
    let cancelled = false;
    getConversationHistory(savedId)
      .then((res) => {
        if (!cancelled && res.messages.length > 0) {
          setMessages(res.messages);
        }
      })
      .catch((err) => {
        if (cancelled) return;
        if (err instanceof ApiError && err.status === 401) {
          clearAuthToken();
          router.replace("/login");
        } else if (err instanceof ApiError && err.status === 404) {
          setSavedConversationId(null);
          setConversationId(null);
        } else {
          setError(err instanceof Error ? err.message : "Failed to load conversation history.");
        }
      });
    return () => {
      cancelled = true;
    };
  }, [router]);

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages, sending]);

  async function handleSend(overrideText?: string, isRetry = false) {
    const text = (overrideText ?? input).trim();
    if (!text || sending) return;

    setError(null);
    setFailedMessage(null);
    if (!overrideText) setInput("");
    if (!isRetry) {
      setMessages((prev) => [...prev, { role: "user", content: text }]);
    }
    setSending(true);

    try {
      const res = await sendChatMessage({
        message: text,
        conversation_id: conversationId,
      });
      setConversationId(res.conversation_id);
      setSavedConversationId(res.conversation_id);
      setMessages((prev) => [
        ...prev,
        {
          role: "assistant",
          content: res.reply,
          actions: res.actions,
          requiresConfirmation: res.requires_confirmation,
          confirmationType: res.confirmation_type,
        },
      ]);
    } catch (err) {
      if (err instanceof ApiError && err.status === 401) {
        clearAuthToken();
        router.replace("/login");
        return;
      }
      setFailedMessage(text);
      setError(err instanceof Error ? err.message : "Failed to send message.");
    } finally {
      setSending(false);
    }
  }

  function handleKeyDown(e: KeyboardEvent<HTMLTextAreaElement>) {
    if (e.key === "Enter" && !e.shiftKey) {
      e.preventDefault();
      handleSend();
    }
  }

  return (
    <div className="mx-auto flex h-[calc(100vh-9rem)] max-w-4xl flex-col rounded-2xl border border-orange-100 bg-white shadow-sm">
      <div className="flex items-center justify-between border-b border-orange-100 px-5 py-3.5">
        <div className="flex items-center gap-2.5">
          <span className="flex h-8 w-8 items-center justify-center rounded-lg bg-orange-600 text-white">
            <Sparkles className="h-4 w-4" />
          </span>
          <div>
            <h1 className="text-base font-bold text-slate-900">Twiggy Genie AI</h1>
            <p className="text-xs text-slate-500">
              {conversationId ? `Conversation #${conversationId}` : "New conversation"}
            </p>
          </div>
        </div>
      </div>

      <div className="flex-1 overflow-y-auto p-5 space-y-4">
        {messages.length === 0 && (
          <div className="rounded-xl border border-dashed border-orange-200 bg-orange-50/50 p-6 text-center text-sm text-slate-600">
            <p className="font-medium text-slate-900">Ask Genie to find food or manage your order</p>
            <p className="mt-1">
              Example: &ldquo;Order something spicy under ₹300 that arrives in 30 minutes.&rdquo;
            </p>
          </div>
        )}

        {messages.map((m, idx) => (
          <div key={idx} className={`flex gap-3 ${m.role === "user" ? "justify-end" : "justify-start"}`}>
            {m.role === "assistant" && (
              <span className="flex h-8 w-8 shrink-0 items-center justify-center rounded-full bg-orange-100 text-orange-700">
                <Bot className="h-4 w-4" />
              </span>
            )}

            <div
              className={`max-w-[80%] space-y-2 rounded-2xl px-4 py-3 text-sm ${
                m.role === "user"
                  ? "bg-orange-600 text-white"
                  : "border border-slate-200 bg-slate-50 text-slate-900"
              }`}
            >
              <p className="whitespace-pre-wrap">{m.content}</p>

              {m.actions && m.actions.length > 0 && (
                <div className="flex flex-wrap gap-1.5 pt-1">
                  {m.actions.map((a, i) => (
                    <span
                      key={i}
                      className={`inline-flex items-center gap-1 rounded-md px-2 py-0.5 text-xs font-medium ${
                        a.status === "ok"
                          ? "bg-emerald-100 text-emerald-800"
                          : "bg-amber-100 text-amber-800"
                      }`}
                    >
                      <Wrench className="h-3 w-3" />
                      {a.tool} ({a.status})
                    </span>
                  ))}
                </div>
              )}

              {m.requiresConfirmation && (
                <div
                  className={`mt-2 rounded-lg border p-3 text-xs ${
                    m.confirmationType === "high_value"
                      ? "border-amber-300 bg-amber-50 text-amber-900"
                      : "border-orange-200 bg-orange-50 text-orange-900"
                  }`}
                >
                  <div className="flex items-center gap-1.5 font-semibold">
                    {m.confirmationType === "high_value" ? (
                      <AlertTriangle className="h-4 w-4 text-amber-600" />
                    ) : (
                      <CheckCircle2 className="h-4 w-4 text-orange-600" />
                    )}
                    <span>
                      {m.confirmationType === "high_value"
                        ? "High-value order (> ₹2,000): explicit confirmation required"
                        : "Order preview ready: reply 'yes' to confirm"}
                    </span>
                  </div>
                </div>
              )}
            </div>

            {m.role === "user" && (
              <span className="flex h-8 w-8 shrink-0 items-center justify-center rounded-full bg-slate-200 text-slate-700">
                <UserIcon className="h-4 w-4" />
              </span>
            )}
          </div>
        ))}

        {sending && (
          <div className="flex items-center gap-2 text-sm text-slate-500">
            <Loader2 className="h-4 w-4 animate-spin text-orange-600" />
            <span>Genie is thinking...</span>
          </div>
        )}
        <div ref={bottomRef} />
      </div>

      {error && (
        <div role="alert" className="mx-5 mb-2 flex items-center justify-between gap-2 rounded-lg border border-red-200 bg-red-50 px-3 py-2 text-xs text-red-700">
          <span>{error}</span>
          {failedMessage && (
            <button
              type="button"
              disabled={sending}
              onClick={() => handleSend(failedMessage, true)}
              className="shrink-0 rounded border border-red-300 bg-white px-2 py-0.5 font-semibold text-red-700 hover:bg-red-100"
            >
              Retry
            </button>
          )}
        </div>
      )}

      <div className="border-t border-slate-200 p-4">
        <div className="flex gap-2">
          <textarea
            rows={2}
            value={input}
            onChange={(e) => setInput(e.target.value)}
            onKeyDown={handleKeyDown}
            placeholder="Ask Genie for food recommendations, cart updates, or order status..."
            className="flex-1 resize-none rounded-xl border border-slate-300 px-3.5 py-2 text-sm text-slate-900 focus:border-orange-500 focus:outline-none focus:ring-2 focus:ring-orange-500/20"
          />
          <button
            type="button"
            disabled={sending || !input.trim()}
            onClick={() => handleSend()}
            aria-label="Send message"
            className="inline-flex items-center justify-center rounded-xl bg-orange-600 px-4 text-white hover:bg-orange-700 disabled:opacity-50"
          >
            {sending ? <Loader2 className="h-4 w-4 animate-spin" /> : <Send className="h-4 w-4" />}
          </button>
        </div>
      </div>
    </div>
  );
}
