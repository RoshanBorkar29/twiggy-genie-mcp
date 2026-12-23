import { useEffect, useRef, useState } from "react";
import { Send, Sparkles } from "lucide-react";
import { streamChat } from "../api/client";
import ToolCallTrace from "./ToolCallTrace";

const QUICK_PROMPTS = [
  "Find top rated open restaurants near me",
  "Show me a menu under ₹350 matching my diet",
  "What is currently in my cart?",
];

export default function ChatPanel({ user, onCommerceUpdated }) {
  const [messages, setMessages] = useState([
    {
      role: "assistant",
      content: `Hi ${user.name}! I'm Twiggy Genie. Tell me what you're craving in ${user.city}—I'll respect your ${user.diet} diet${
        user.allergens?.length ? ` and avoid ${user.allergens.join(", ")}` : ""
      }.`,
      traces: [],
    },
  ]);
  const [input, setInput] = useState("");
  const [streaming, setStreaming] = useState(false);
  const endRef = useRef(null);

  useEffect(() => {
    endRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages]);

  async function sendMessage(text) {
    const trimmed = text.trim();
    if (!trimmed || streaming) return;

    const userMsg = { role: "user", content: trimmed };
    const nextHistory = [...messages, userMsg];
    const assistantIndex = nextHistory.length;

    setMessages([...nextHistory, { role: "assistant", content: "", traces: [] }]);
    setInput("");
    setStreaming(true);

    const apiHistory = nextHistory.map((m) => ({ role: m.role, content: m.content }));

    try {
      await streamChat(apiHistory, (eventName, data) => {
        setMessages((prev) => {
          const updated = [...prev];
          const target = { ...updated[assistantIndex] };
          const traces = [...(target.traces || [])];

          if (eventName === "tool_call") {
            traces.push({ name: data.name, args: data.args });
            target.traces = traces;
          } else if (eventName === "tool_result") {
            const idx = [...traces]
              .reverse()
              .findIndex((t) => t.name === data.name && t.output === undefined);
            if (idx !== -1) {
              const realIdx = traces.length - 1 - idx;
              traces[realIdx] = { ...traces[realIdx], output: data.output };
              target.traces = traces;
            }
          } else if (eventName === "token") {
            target.content = (target.content || "") + (data.content || "");
          } else if (eventName === "done") {
            if (!target.content && data.content) {
              target.content = data.content;
            }
          } else if (eventName === "error") {
            target.content = `Error: ${data.message || "Something went wrong."}`;
          }

          updated[assistantIndex] = target;
          return updated;
        });

        if (eventName === "tool_result") {
          onCommerceUpdated?.();
        }
      });
    } catch (err) {
      setMessages((prev) => {
        const updated = [...prev];
        updated[assistantIndex] = {
          ...updated[assistantIndex],
          content: `Request error: ${err.message}`,
        };
        return updated;
      });
    } finally {
      setStreaming(false);
      onCommerceUpdated?.();
    }
  }

  return (
    <div className="flex h-full flex-col rounded-2xl border border-neutral-800 bg-neutral-900/60">
      <div className="flex items-center justify-between border-b border-neutral-800 px-4 py-3">
        <div className="flex items-center gap-2">
          <Sparkles className="h-4 w-4 text-emerald-400" />
          <h2 className="text-sm font-semibold text-neutral-100">Genie Chat</h2>
        </div>
        <span className="text-xs text-neutral-500">
          {streaming ? "Thinking…" : "Ready"}
        </span>
      </div>

      <div className="flex-1 space-y-4 overflow-y-auto p-4">
        {messages.map((msg, i) => (
          <div
            key={i}
            className={`flex ${msg.role === "user" ? "justify-end" : "justify-start"}`}
          >
            <div
              className={`max-w-[85%] rounded-2xl px-4 py-2.5 text-sm leading-relaxed ${
                msg.role === "user"
                  ? "bg-emerald-500 text-neutral-950 font-medium"
                  : "border border-neutral-800 bg-neutral-900 text-neutral-100"
              }`}
            >
              {msg.role === "assistant" && <ToolCallTrace traces={msg.traces} />}
              <div className="whitespace-pre-wrap">
                {msg.content || (streaming && i === messages.length - 1 ? "…" : "")}
              </div>
            </div>
          </div>
        ))}
        <div ref={endRef} />
      </div>

      {messages.length <= 1 && (
        <div className="flex flex-wrap gap-2 px-4 pb-2">
          {QUICK_PROMPTS.map((prompt) => (
            <button
              key={prompt}
              type="button"
              onClick={() => sendMessage(prompt)}
              className="rounded-full border border-neutral-800 bg-neutral-950 px-3 py-1 text-xs text-neutral-300 transition hover:border-emerald-500/50 hover:text-emerald-300"
            >
              {prompt}
            </button>
          ))}
        </div>
      )}

      <form
        onSubmit={(e) => {
          e.preventDefault();
          sendMessage(input);
        }}
        className="flex items-center gap-2 border-t border-neutral-800 p-3"
      >
        <input
          type="text"
          value={input}
          onChange={(e) => setInput(e.target.value)}
          disabled={streaming}
          placeholder="Ask Genie to find dishes, add to cart, or order…"
          className="flex-1 rounded-xl border border-neutral-800 bg-neutral-950 px-3.5 py-2.5 text-sm text-neutral-100 placeholder-neutral-500 outline-none focus:border-emerald-500 disabled:opacity-60"
        />
        <button
          type="submit"
          disabled={streaming || !input.trim()}
          className="flex h-10 w-10 items-center justify-center rounded-xl bg-emerald-500 text-neutral-950 transition hover:bg-emerald-400 disabled:opacity-40"
        >
          <Send className="h-4 w-4" />
        </button>
      </form>
    </div>
  );
}
