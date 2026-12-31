import React, { useState, useEffect, useRef } from "react";

function FormattedMessage({ text }) {
  const lines = String(text || "").split("\n");
  return (
    <div style={{ display: "flex", flexDirection: "column", gap: 5 }}>
      {lines.map((line, idx) => {
        const trimmed = line.trim();
        if (!trimmed) return <div key={idx} style={{ height: 4 }} />;

        const isBullet = /^[-*•]\s+/.test(trimmed);
        const cleanLine = isBullet ? trimmed.replace(/^[-*•]\s+/, "") : trimmed;

        // Parse **bold** and [Agent] tags properly
        const parts = cleanLine.split(/(\*\*[^*]+\*\*|\[[^\]]+\])/g);
        const rendered = parts.map((part, pIdx) => {
          if (part.startsWith("**") && part.endsWith("**")) {
            return (
              <strong key={pIdx} style={{ color: "var(--text, #f8fafc)", fontWeight: 700 }}>
                {part.slice(2, -2)}
              </strong>
            );
          }
          if (part.startsWith("[") && part.endsWith("]")) {
            return (
              <span
                key={pIdx}
                style={{
                  display: "inline-block",
                  marginLeft: 4,
                  padding: "1px 6px",
                  borderRadius: 5,
                  fontSize: 10,
                  fontWeight: 600,
                  background: "rgba(56, 189, 248, 0.14)",
                  color: "var(--cyan, #38bdf8)",
                  border: "1px solid rgba(56, 189, 248, 0.3)",
                }}
              >
                {part.slice(1, -1)}
              </span>
            );
          }
          return <span key={pIdx}>{part}</span>;
        });

        if (isBullet) {
          return (
            <div key={idx} style={{ display: "flex", gap: 6, alignItems: "flex-start" }}>
              <span style={{ color: "var(--cyan, #38bdf8)", fontWeight: 700 }}>•</span>
              <span style={{ flex: 1 }}>{rendered}</span>
            </div>
          );
        }
        return <div key={idx}>{rendered}</div>;
      })}
    </div>
  );
}

export default function AiChatbot({
  ticker = "TCS",
  peerTicker = "INFY",
  riskProfile = "Moderate",
  reportContext,
  apiBase,
}) {
  const [open, setOpen] = useState(false);
  const [text, setText] = useState("");
  const [msgs, setMsgs] = useState([]);
  const [busy, setBusy] = useState(false);
  const [listening, setListening] = useState(false);
  const [copiedIdx, setCopiedIdx] = useState(null);
  const endRef = useRef(null);

  const quickChips = [
    "Summarize Risks",
    `Compare with ${peerTicker}`,
    "Key PDF Red Flags",
    `Verdict for ${riskProfile} investor?`,
  ];

  useEffect(() => {
    setMsgs([
      {
        role: "assistant",
        time: new Date().toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" }),
        content: `Hello! I have analyzed **${ticker}**. Ask me any follow-up questions about fundamentals, technical signals, peer comparison, or risk scenarios.`,
      },
    ]);
  }, [ticker]);

  useEffect(() => {
    endRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [msgs, busy, open]);

  async function askQuestion(questionText) {
    const q = (questionText || text).trim();
    if (!q || busy) return;
    const now = new Date().toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" });

    setText("");
    setBusy(true);
    setMsgs((m) => [...m, { role: "user", time: now, content: q }]);

   const context = Object.fromEntries(
      Object.entries(reportContext?.agents || {}).map(([k, a]) => [
        k,
        {
          label: a.label,
          summary: a.summary,
          insights: a.insights,
          metrics: a.metrics,
        },
      ])
    );
    let reply = "Unable to connect to the AI Analyst service. Please verify the backend server is running.";
    try {
      const res = await fetch(`${apiBase}/api/chat`, {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          Authorization: `Bearer ${localStorage.getItem("token") || ""}`,
        },
        body: JSON.stringify({
          ticker,
          message: q,
          risk_profile: riskProfile,
          report_context: context,
        }),
      });
      if (res.ok) {
        const data = await res.json();
        reply = data.reply || "No response generated.";
      } else {
        reply = `Request failed with status **${res.status}**. Please check API configuration.`;
      }
    } catch {
      /* keep fallback reply */
    }

    setMsgs((m) => [
      ...m,
      {
        role: "assistant",
        time: new Date().toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" }),
        content: reply,
      },
    ]);
    setBusy(false);
  }

  function startVoice() {
    const SR = window.SpeechRecognition || window.webkitSpeechRecognition;
    if (!SR) return alert("Voice recognition is not supported in this browser. Try Chrome or Edge.");
    const rec = new SR();
    rec.lang = "en-IN";
    rec.onstart = () => setListening(true);
    rec.onend = () => setListening(false);
    rec.onresult = (e) => {
      const transcript = e.results?.[0]?.[0]?.transcript;
      if (transcript) setText(transcript);
    };
    rec.start();
  }

  function copyText(content, idx) {
    navigator.clipboard?.writeText(content);
    setCopiedIdx(idx);
    setTimeout(() => setCopiedIdx(null), 1500);
  }

  return (
    <div style={{ position: "fixed", right: 22, bottom: 22, zIndex: 120 }}>
      {open && (
        <div
          style={{
            width: 390,
            maxWidth: "calc(100vw - 28px)",
            height: 520,
            maxHeight: "calc(100vh - 96px)",
            marginBottom: 12,
            background: "var(--card, #111b2e)",
            border: "1px solid var(--line, #1e2c48)",
            borderRadius: 16,
            boxShadow: "0 24px 54px rgba(0, 0, 0, 0.55)",
            display: "flex",
            flexDirection: "column",
            overflow: "hidden",
            backdropFilter: "blur(12px)",
          }}
        >
          {/* Executive Header */}
          <div
            style={{
              padding: "12px 15px",
              background: "linear-gradient(135deg, rgba(37,99,235,0.22), rgba(15,23,42,0.95))",
              borderBottom: "1px solid var(--line, #1e2c48)",
              display: "flex",
              alignItems: "center",
              justifyContent: "space-between",
              gap: 8,
            }}
          >
            <div style={{ display: "flex", alignItems: "center", gap: 10 }}>
              <div
                style={{
                  width: 34,
                  height: 34,
                  borderRadius: 10,
                  background: "var(--blue, #2563eb)",
                  display: "grid",
                  placeItems: "center",
                  color: "#fff",
                  fontSize: 16,
                  fontWeight: 800,
                  boxShadow: "0 4px 12px rgba(37,99,235,0.4)",
                }}
              >
                AI
              </div>
              <div>
                <div style={{ display: "flex", alignItems: "center", gap: 6 }}>
                  <span style={{ fontWeight: 700, fontSize: 13.5, color: "var(--text, #f1f5f9)" }}>
                    AI Analyst Chatbot
                  </span>
                  <span
                    style={{
                      width: 7,
                      height: 7,
                      borderRadius: "50%",
                      background: "#10b981",
                      boxShadow: "0 0 6px #10b981",
                    }}
                  />
                </div>
                <div style={{ fontSize: 11, color: "var(--muted, #8da2c0)" }}>
                  Context: <b style={{ color: "var(--cyan, #38bdf8)" }}>{ticker}</b> · Profile:{" "}
                  <span style={{ color: "var(--amber, #f59e0b)" }}>{riskProfile}</span>
                </div>
              </div>
            </div>

            <div style={{ display: "flex", alignItems: "center", gap: 6 }}>
              {msgs.length > 1 && (
                <button
                  type="button"
                  onClick={() =>
                    setMsgs([
                      {
                        role: "assistant",
                        time: new Date().toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" }),
                        content: `Chat cleared. Ready for new questions on **${ticker}**.`,
                      },
                    ])
                  }
                  title="Reset conversation"
                  style={{
                    background: "var(--card2, #0d1526)",
                    border: "1px solid var(--line, #1e2c48)",
                    color: "var(--muted, #8da2c0)",
                    borderRadius: 7,
                    padding: "4px 8px",
                    fontSize: 11,
                    cursor: "pointer",
                  }}
                >
                  Reset
                </button>
              )}
              <button
                type="button"
                onClick={() => setOpen(false)}
                aria-label="Close chatbot"
                style={{
                  background: "var(--card2, #0d1526)",
                  border: "1px solid var(--line, #1e2c48)",
                  color: "var(--soft, #cbd5e1)",
                  borderRadius: 7,
                  width: 26,
                  height: 26,
                  display: "grid",
                  placeItems: "center",
                  fontSize: 13,
                  cursor: "pointer",
                }}
              >
                ✕
              </button>
            </div>
          </div>

          {/* Conversation Feed */}
          <div
            style={{
              flex: 1,
              overflowY: "auto",
              padding: "13px 14px",
              display: "flex",
              flexDirection: "column",
              gap: 11,
            }}
          >
            {msgs.map((m, i) => {
              const isUser = m.role === "user";
              return (
                <div
                  key={i}
                  style={{
                    alignSelf: isUser ? "flex-end" : "flex-start",
                    maxWidth: "88%",
                    display: "flex",
                    flexDirection: "column",
                    alignItems: isUser ? "flex-end" : "flex-start",
                    gap: 3,
                  }}
                >
                  <div
                    style={{
                      padding: "9px 12px",
                      borderRadius: isUser ? "13px 13px 3px 13px" : "13px 13px 13px 3px",
                      background: isUser
                        ? "linear-gradient(135deg, #2563eb, #1d4ed8)"
                        : "var(--card2, #0d1526)",
                      border: isUser ? "none" : "1px solid var(--line, #1e2c48)",
                      color: isUser ? "#ffffff" : "var(--soft, #cbd5e1)",
                      fontSize: 12.2,
                      lineHeight: 1.5,
                      boxShadow: isUser ? "0 4px 12px rgba(37,99,235,0.28)" : "none",
                    }}
                  >
                    {isUser ? m.content : <FormattedMessage text={m.content} />}
                  </div>

                  <div style={{ display: "flex", alignItems: "center", gap: 8, padding: "0 3px" }}>
                    <span style={{ fontSize: 10, color: "var(--dim, #5b6f8e)" }}>{m.time}</span>
                    {!isUser && i > 0 && (
                      <button
                        type="button"
                        onClick={() => copyText(m.content, i)}
                        style={{
                          background: "none",
                          border: 0,
                          padding: 0,
                          fontSize: 10,
                          color: copiedIdx === i ? "var(--green, #10b981)" : "var(--muted, #8da2c0)",
                          cursor: "pointer",
                        }}
                      >
                        {copiedIdx === i ? "✓ Copied" : "Copy"}
                      </button>
                    )}
                  </div>
                </div>
              );
            })}

            {busy && (
              <div
                style={{
                  alignSelf: "flex-start",
                  padding: "9px 13px",
                  borderRadius: "13px 13px 13px 3px",
                  background: "var(--card2, #0d1526)",
                  border: "1px solid var(--line, #1e2c48)",
                  color: "var(--cyan, #38bdf8)",
                  fontSize: 12,
                  display: "flex",
                  alignItems: "center",
                  gap: 6,
                }}
              >
                <span>Synthesizing agent insights</span>
                <span style={{ letterSpacing: 2 }}>•••</span>
              </div>
            )}
            <div ref={endRef} />
          </div>

          {/* Quick Prompt Chips */}
          <div
            style={{
              padding: "8px 12px",
              borderTop: "1px solid var(--line, #1e2c48)",
              background: "var(--panel, #0f172a)",
              display: "flex",
              flexWrap: "wrap",
              gap: 6,
            }}
          >
            {quickChips.map((chip) => (
              <button
                key={chip}
                type="button"
                disabled={busy}
                onClick={() => askQuestion(chip)}
                style={{
                  background: "var(--card2, #0d1526)",
                  border: "1px solid var(--line, #1e2c48)",
                  color: "var(--cyan, #38bdf8)",
                  borderRadius: 999,
                  padding: "4px 10px",
                  fontSize: 11,
                  fontWeight: 600,
                  cursor: busy ? "not-allowed" : "pointer",
                }}
              >
                {chip}
              </button>
            ))}
          </div>

          {/* Input Bar */}
          <form
            onSubmit={(e) => {
              e.preventDefault();
              askQuestion(text);
            }}
            style={{
              padding: "9px 12px 11px",
              background: "var(--panel, #0f172a)",
              borderTop: "1px solid var(--line, #1e2c48)",
              display: "flex",
              gap: 7,
              alignItems: "center",
            }}
          >
            <input
              value={text}
              onChange={(e) => setText(e.target.value)}
              placeholder={`Ask AI Analyst anything about ${ticker}...`}
              style={{
                flex: 1,
                background: "var(--card2, #0d1526)",
                color: "var(--text, #f1f5f9)",
                border: "1px solid var(--line, #1e2c48)",
                borderRadius: 9,
                padding: "8px 11px",
                fontSize: 12.2,
                outline: "none",
              }}
            />
            <button
              type="button"
              onClick={startVoice}
              title={listening ? "Listening..." : "Voice Query"}
              style={{
                background: listening ? "var(--red, #ef4444)" : "var(--card2, #0d1526)",
                border: "1px solid var(--line, #1e2c48)",
                color: listening ? "#fff" : "var(--soft, #cbd5e1)",
                borderRadius: 9,
                padding: "8px 10px",
                cursor: "pointer",
                fontSize: 12,
              }}
            >
              {listening ? "●" : "🎤"}
            </button>
            <button
              type="submit"
              className="dx-btn"
              disabled={busy || !text.trim()}
              style={{ borderRadius: 9, padding: "8px 13px", fontSize: 12 }}
            >
              Send ➤
            </button>
          </form>
        </div>
      )}

      {/* Floating Launcher Pill */}
      <button
        type="button"
        onClick={() => setOpen(!open)}
        style={{
          float: "right",
          background: "linear-gradient(135deg, #2563eb, #1d4ed8)",
          color: "#ffffff",
          border: "1px solid rgba(255, 255, 255, 0.16)",
          borderRadius: 999,
          padding: "11px 18px",
          fontSize: 12.5,
          fontWeight: 700,
          cursor: "pointer",
          boxShadow: "0 10px 28px rgba(37, 99, 235, 0.45)",
          display: "inline-flex",
          alignItems: "center",
          gap: 8,
        }}
      >
        <span
          style={{
            width: 8,
            height: 8,
            borderRadius: "50%",
            background: "#34d399",
          }}
        />
        {open ? "Close Analyst" : "AI Analyst Chatbot"}
      </button>
    </div>
  );
}