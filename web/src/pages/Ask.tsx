import { useState, useRef, useEffect, useCallback } from "react";
import { Send, ThumbsUp, ThumbsDown, Sparkles, BookOpen } from "lucide-react";
import { streamQuery, fetchSummaries } from "@/lib/api";
import { formatAnswerText } from "@/lib/formatAnswer";
import type { Message, Source } from "@/lib/types";
import { CitationChip } from "@/components/CitationChip";
import { SourcePanel } from "@/components/SourcePanel";
import { Button } from "@/components/Button";
import { cn } from "@/lib/utils";

// Parse [1][2] citation markers out of answer text and render as chips
function AnswerContent({
  content,
  sources,
  onCitationClick,
  activeIndex,
}: {
  content: string;
  sources: Source[];
  onCitationClick: (i: number) => void;
  activeIndex: number | null;
}) {
  const formattedContent = formatAnswerText(content);
  // Split on citation markers like [1], [2]
  const parts = formattedContent.split(/(\[\d+\])/g);
  return (
    <span className="leading-relaxed whitespace-pre-wrap">
      {parts.map((part, i) => {
        const match = part.match(/^\[(\d+)\]$/);
        if (match) {
          const idx = parseInt(match[1]);
          return (
            <CitationChip
              key={i}
              index={idx}
              active={activeIndex === idx}
              onClick={() => onCitationClick(idx)}
            />
          );
        }
        return <span key={i}>{part}</span>;
      })}
    </span>
  );
}

export function AskPage() {
  const [messages, setMessages] = useState<Message[]>([]);
  const [input, setInput] = useState("");
  const [loading, setLoading] = useState(false);
  const [activeSources, setActiveSources] = useState<Source[]>([]);
  const [activeIndex, setActiveIndex] = useState<number | null>(null);
  const [hasDocuments, setHasDocuments] = useState<boolean | null>(null);
  const bottomRef = useRef<HTMLDivElement>(null);
  const inputRef = useRef<HTMLTextAreaElement>(null);

  useEffect(() => {
    fetchSummaries()
      .then((s) => setHasDocuments(s.length > 0))
      .catch(() => setHasDocuments(false));
  }, []);

  // Auto-scroll to bottom on new messages
  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages]);

  // Cmd+K / Ctrl+K focuses the input
  useEffect(() => {
    const handler = (e: KeyboardEvent) => {
      if ((e.metaKey || e.ctrlKey) && e.key === "k") {
        e.preventDefault();
        inputRef.current?.focus();
      }
    };
    window.addEventListener("keydown", handler);
    return () => window.removeEventListener("keydown", handler);
  }, []);

  const handleCitationClick = useCallback((index: number) => {
    setActiveIndex((prev) => (prev === index ? null : index));
  }, []);

  const submit = useCallback(
    async (query: string) => {
      if (!query.trim() || loading) return;
      setInput("");
      setLoading(true);
      setActiveIndex(null);

      // Add user message immediately
      const userMsg: Message = {
        id: crypto.randomUUID(),
        role: "user",
        content: query,
        timestamp: new Date(),
      };
      setMessages((prev) => [...prev, userMsg]);

      // Placeholder assistant message — we'll stream into it
      const assistantId = crypto.randomUUID();
      const assistantMsg: Message = {
        id: assistantId,
        role: "assistant",
        content: "",
        sources: [],
        timestamp: new Date(),
      };
      setMessages((prev) => [...prev, assistantMsg]);

      try {
        let sources: Source[] = [];
        let fullContent = "";

        for await (const event of streamQuery(query)) {
          if (event.type === "sources") {
            sources = event.sources ?? [];
            setActiveSources(sources);
            // Update the assistant message with sources
            setMessages((prev) =>
              prev.map((m) =>
                m.id === assistantId ? { ...m, sources } : m
              )
            );
          } else if (event.type === "token") {
            fullContent += event.text ?? "";
            setMessages((prev) =>
              prev.map((m) =>
                m.id === assistantId ? { ...m, content: fullContent } : m
              )
            );
          } else if (event.type === "error") {
            fullContent = event.message ?? "Answer generation failed.";
            setMessages((prev) =>
              prev.map((m) =>
                m.id === assistantId ? { ...m, content: fullContent } : m
              )
            );
          } else if (event.type === "done") {
            setMessages((prev) =>
              prev.map((m) =>
                m.id === assistantId
                  ? { ...m, low_confidence: event.low_confidence }
                  : m
              )
            );
          }
        }
        if (!fullContent.trim()) {
          setMessages((prev) =>
            prev.map((m) =>
              m.id === assistantId
                ? { ...m, content: "The model returned no answer text. Check the API terminal for details." }
                : m
            )
          );
        }
      } catch (err) {
        setMessages((prev) =>
          prev.map((m) =>
            m.id === assistantId
              ? { ...m, content: err instanceof Error ? `Answer generation failed: ${err.message}` : "Answer generation failed. Check the API terminal for details." }
              : m
          )
        );
      } finally {
        setLoading(false);
      }
    },
    [loading]
  );

  const handleKeyDown = (e: React.KeyboardEvent<HTMLTextAreaElement>) => {
    if (e.key === "Enter" && !e.shiftKey) {
      e.preventDefault();
      submit(input);
    }
  };

  return (
    <div className="flex h-screen overflow-hidden">
      {/* Chat area */}
      <div className="flex flex-col flex-1 min-w-0">
        {/* Messages */}
        <div className="flex-1 overflow-y-auto px-6 py-6 space-y-6">
          {messages.length === 0 && (
            <div className="flex flex-col items-center justify-center h-full gap-4 text-center">
              <div className="w-12 h-12 rounded-2xl bg-[var(--color-primary)]/15 flex items-center justify-center">
                <Sparkles size={22} className="text-[var(--color-primary)]" />
              </div>
              {hasDocuments === false ? (
                <div className="flex flex-col items-center gap-2">
                  <BookOpen size={18} className="text-[var(--color-text-muted)]" />
                  <p className="text-sm font-medium text-[var(--color-text)]">
                    No documents in your library yet
                  </p>
                  <p className="text-xs text-[var(--color-text-muted)] max-w-xs">
                    Upload your files in the Library tab first, then come back to ask questions.
                  </p>
                </div>
              ) : (
                <div>
                  <h2 className="text-lg font-semibold text-[var(--color-text)]">
                    Ask anything about your docs
                  </h2>
                  <p className="text-sm text-[var(--color-text-muted)] mt-1">
                    Press{" "}
                    <kbd className="px-1.5 py-0.5 rounded bg-[var(--color-surface-2)] border border-[var(--color-border)] text-xs">
                      Ctrl+K
                    </kbd>{" "}
                    to focus
                  </p>
                </div>
              )}
            </div>
          )}

          {messages.map((msg) => (
            <div
              key={msg.id}
              className={cn("flex gap-3", msg.role === "user" ? "justify-end" : "justify-start")}
            >
              {msg.role === "assistant" && (
                <div className="w-7 h-7 rounded-full bg-[var(--color-primary)]/20 flex items-center justify-center shrink-0 mt-0.5">
                  <Sparkles size={13} className="text-[var(--color-primary)]" />
                </div>
              )}

              <div
                className={cn(
                  "max-w-[75%] rounded-[var(--radius-lg)] px-4 py-3 text-sm",
                  msg.role === "user"
                    ? "bg-[var(--color-primary)] text-white rounded-br-sm"
                    : "bg-[var(--color-surface)] border border-[var(--color-border)] rounded-bl-sm"
                )}
              >
                {msg.role === "assistant" ? (
                  <>
                    {msg.content ? (
                      <AnswerContent
                        content={msg.content}
                        sources={msg.sources ?? []}
                        onCitationClick={(i) => {
                          setActiveSources(msg.sources ?? []);
                          handleCitationClick(i);
                        }}
                        activeIndex={activeIndex}
                      />
                    ) : (
                      // Streaming skeleton
                      <div className="flex gap-1 items-center h-4">
                        {[0, 1, 2].map((i) => (
                          <div
                            key={i}
                            className="w-1.5 h-1.5 rounded-full bg-[var(--color-text-muted)] animate-bounce"
                            style={{ animationDelay: `${i * 0.15}s` }}
                          />
                        ))}
                      </div>
                    )}

                    {/* Low confidence warning */}
                    {msg.low_confidence && (
                      <p className="mt-2 text-xs text-[var(--color-warning)] border-t border-[var(--color-border)] pt-2">
                        Low confidence — answer may be incomplete.
                      </p>
                    )}

                    {/* Thumbs up/down */}
                    {msg.content && (
                      <div className="flex gap-1 mt-2 pt-2 border-t border-[var(--color-border)]">
                        <button className="p-1 rounded hover:bg-[var(--color-surface-2)] text-[var(--color-text-muted)] hover:text-[var(--color-success)] transition-colors">
                          <ThumbsUp size={13} />
                        </button>
                        <button className="p-1 rounded hover:bg-[var(--color-surface-2)] text-[var(--color-text-muted)] hover:text-[var(--color-danger)] transition-colors">
                          <ThumbsDown size={13} />
                        </button>
                      </div>
                    )}
                  </>
                ) : (
                  msg.content
                )}
              </div>
            </div>
          ))}
          <div ref={bottomRef} />
        </div>

        {/* Input bar */}
        <div className="px-6 py-4 border-t border-[var(--color-border)] bg-[var(--color-surface)]">
          <div className="flex gap-3 items-end max-w-3xl mx-auto">
            <textarea
              ref={inputRef}
              value={input}
              onChange={(e) => setInput(e.target.value)}
              onKeyDown={handleKeyDown}
              placeholder={hasDocuments === false ? "Upload documents in Library first…" : "Ask about your docs… (Ctrl+K)"}
              disabled={hasDocuments === false}
              rows={1}
              className="flex-1 resize-none bg-[var(--color-surface-2)] border border-[var(--color-border)] rounded-[var(--radius-md)] px-4 py-2.5 text-sm text-[var(--color-text)] placeholder:text-[var(--color-text-muted)] focus:outline-none focus:border-[var(--color-primary)] transition-colors max-h-32 overflow-y-auto"
              style={{ fieldSizing: "content" } as React.CSSProperties}
            />
            <Button
              onClick={() => submit(input)}
              disabled={!input.trim() || loading || hasDocuments === false}
              size="md"
              className="shrink-0"
            >
              <Send size={15} />
            </Button>
          </div>
        </div>
      </div>

      {/* Source panel — right sidebar, only shown when sources exist */}
      {activeSources.length > 0 && (
        <div className="w-80 shrink-0 border-l border-[var(--color-border)] bg-[var(--color-surface)] p-4 overflow-y-auto">
          <SourcePanel
            sources={activeSources}
            activeIndex={activeIndex}
            onSelect={handleCitationClick}
          />
        </div>
      )}
    </div>
  );
}
