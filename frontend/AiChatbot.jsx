// frontend/src/components/AiChatbot.jsx
import React, { useState } from "react";

export default function AiChatbot({ ticker = "TCS", riskProfile = "Moderate", reportContext = null, apiBase = "http://127.0.0.1:8000" }) {
  const [open, setOpen] = useState(false);
  const [input, setInput] = useState("");
  const [loading, setLoading] = useState(false);
  const [messages, setMessages] = useState([
    {
      role: "assistant",
      content: `Hello! I have analyzed ${ticker}. Ask me any follow-up questions about this report, comparison, or risks.`,
    },
  ]);

  const sendMessage = async (textToSend) => {
    const query = (textToSend ?? input).trim();
    if (!query) return;

    setMessages((prev) => [...prev, { role: "user", content: query }]);
    setInput("");
    setLoading(true);

    try {
      const res = await fetch(`${apiBase}/api/chat`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          ticker,
          message: query,
          risk_profile: riskProfile,
          report_context: reportContext,
        }),
      });
      const data = await res.json();
      setMessages((prev) => [...prev, { role: "assistant", content: data.reply }]);
    } catch {
      setMessages((prev) => [
        ...prev,
        { role: "assistant", content: "Could not reach backend /api/chat. Check if uvicorn is running." },
      ]);
    } finally {
      setLoading(false);
    }
  };

  const handleVoiceInput = () => {
    const SpeechRecognition = window.SpeechRecognition || window.webkitSpeechRecognition;
    if (!SpeechRecognition) return alert("Voice input not supported in this browser.");
    const recognition = new SpeechRecognition();
    recognition.lang = "en-IN";
    recognition.onresult = (e) => {
      const transcript = e.results[0][0].transcript;
      setInput(transcript);
    };
    recognition.start();
  };

  if (!open) {
    return (
      <button
        onClick={() => setOpen(true)}
        className="fixed bottom-5 right-5 z-50 rounded-full bg-indigo-600 px-5 py-3 text-sm font-semibold text-white shadow-lg hover:bg-indigo-500 transition"
      >
        🤖 Ask AI Analyst
      </button>
    );
  }

  return (
    <div className="fixed bottom-5 right-5 z-50 flex h-[480px] w-[360px] flex-col rounded-2xl border border-slate-700 bg-slate-900 text-slate-100 shadow-2xl">
      {/* Header */}
      <div className="flex items-center justify-between border-b border-slate-700 px-4 py-3">
        <div className="flex items-center gap-2">
          <span className="text-lg">🤖</span>
          <div>
            <p className="text-sm font-semibold">AI Analyst Chatbot</p>
            <p className="text-[11px] text-slate-400">
              {ticker} • Risk: {riskProfile}
            </p>
          </div>
        </div>
        <button onClick={() => setOpen(false)} className="text-slate-400 hover:text-white">
          ✕
        </button>
      </div>

      {/* Messages */}
      <div className="flex-1 space-y-3 overflow-y-auto p-3 text-xs">
        {messages.map((m, i) => (
          <div
            key={i}
            className={`max-w-[85%] rounded-xl px-3 py-2 leading-relaxed ${
              m.role === "user"
                ? "ml-auto bg-indigo-600 text-white"
                : "mr-auto bg-slate-800 text-slate-200 border border-slate-700"
            }`}
          >
            {m.content}
          </div>
        ))}
        {loading && <div className="text-slate-400 italic">Thinking...</div>}
      </div>

      {/* Quick Prompts */}
      <div className="flex flex-wrap gap-1.5 border-t border-slate-800 px-3 py-2">
        {["Summarize Risks", "Compare with INFY", "Key PDF Red Flags"].map((q) => (
          <button
            key={q}
            onClick={() => sendMessage(q)}
            className="rounded-lg border border-slate-700 bg-slate-800 px-2.5 py-1 text-[11px] text-slate-300 hover:bg-slate-700"
          >
            {q}
          </button>
        ))}
      </div>

      {/* Input */}
      <div className="flex items-center gap-2 border-t border-slate-700 p-3">
        <input
          value={input}
          onChange={(e) => setInput(e.target.value)}
          onKeyDown={(e) => e.key === "Enter" && sendMessage()}
          placeholder={`Ask AI Analyst anything about ${ticker}...`}
          className="flex-1 rounded-lg border border-slate-700 bg-slate-800 px-3 py-2 text-xs text-white focus:border-indigo-500 focus:outline-none"
        />
        <button
          onClick={handleVoiceInput}
          title="Voice Query"
          className="rounded-lg bg-slate-800 px-2.5 py-2 text-sm hover:bg-slate-700"
        >
          🎤
        </button>
        <button
          onClick={() => sendMessage()}
          className="rounded-lg bg-indigo-600 px-3 py-2 text-xs font-semibold text-white hover:bg-indigo-500"
        >
          Send
        </button>
      </div>
    </div>
  );
}