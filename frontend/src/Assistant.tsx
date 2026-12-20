import { useEffect, useRef } from "react";
import { Square } from "lucide-react";
import type { Mode } from "./orb";

export function GlassOrb({ mode }: { mode: Mode }) {
  const canvas = useRef<HTMLCanvasElement>(null);
  const current = useRef(mode);
  useEffect(() => { current.current = mode; }, [mode]);

  useEffect(() => {
    const element = canvas.current;
    if (!element || !window.WebGLRenderingContext) return;
    let disposed = false;
    let cleanup: (() => void) | undefined;
    void import("./orb").then(({ mountOrb }) => {
      if (!disposed) cleanup = mountOrb(element, () => current.current);
    }).catch(() => { element.hidden = true; });
    return () => {
      disposed = true;
      cleanup?.();
    };
  }, []);

  return <div className="glass" aria-hidden="true"><canvas hidden ref={canvas} /></div>;
}

export function Assistant({ mode, stop, preparing = false }: { mode: Mode; stop: () => void; preparing?: boolean }) {
  return <section className="assistant" data-mode={mode} aria-label="Voice assistant">
    <div className="stage" aria-hidden="true"><GlassOrb mode={mode} /></div>
    <div className="orb-info">
      <h2>DeskPilot AI</h2>
      <div className="orb-status" role="status">
        <span className="signal" aria-hidden="true"><i /><i /><i /><i /><i /></span>
        {preparing ? "Preparing audio" : mode === "Idle" ? "Ready to help" : mode}
        {(preparing || mode === "Speaking") && <button aria-label="Stop speaking" onClick={stop}><Square size={12} fill="currentColor" /> Stop</button>}
      </div>
    </div>
  </section>;
}
