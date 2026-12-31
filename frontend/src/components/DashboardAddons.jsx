import React, { useState } from "react";

export function RiskProfileSelector({ value, onChange }) {
  return (
    <select className="dx-pill" value={value} onChange={(e) => onChange(e.target.value)} aria-label="Risk profile">
      {["Conservative", "Moderate", "Aggressive"].map((x) => <option key={x}>{x}</option>)}
    </select>
  );
}

export function AudioSummaryButton({ text }) {
  const [on, setOn] = useState(false);
  const toggle = () => {
    const synth = window.speechSynthesis;
    if (!synth) return;
    synth.cancel();
    if (on) return setOn(false);
    const u = new SpeechSynthesisUtterance(text);
    u.onend = () => setOn(false);
    synth.speak(u);
    setOn(true);
  };
  return <button type="button" className="dx-btn ghost" onClick={toggle}>{on ? "Stop audio" : "Listen"}</button>;
}
