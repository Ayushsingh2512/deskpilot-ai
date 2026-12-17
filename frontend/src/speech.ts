import { useEffect, useRef, useState } from "react";

export type VoiceState = "Idle" | "Listening" | "Transcribing" | "Speaking" | "Error";
type SpeechResult = { readonly length: number; [index: number]: { [index: number]: { transcript: string } } };
interface Recognition {
  lang: string;
  interimResults: boolean;
  continuous: boolean;
  start(): void;
  stop(): void;
  abort(): void;
  onresult: ((event: { results: SpeechResult }) => void) | null;
  onerror: ((event: { error: string }) => void) | null;
  onend: (() => void) | null;
}

interface SpeechWindow extends Window {
  SpeechRecognition?: new () => Recognition;
  webkitSpeechRecognition?: new () => Recognition;
}

export interface VoiceAdapter {
  supportsRecognition: boolean;
  supportsSpeech: boolean;
  listen(update: (value: string) => void, fail: (reason: string) => void, end: () => void): Recognition | null;
  speak(answer: string, end: () => void, fail: () => void): void;
  stop(): void;
}

export const browserVoice: VoiceAdapter = {
  get supportsRecognition() {
    const browser = window as SpeechWindow;
    return Boolean(browser.SpeechRecognition || browser.webkitSpeechRecognition);
  },
  get supportsSpeech() {
    return "speechSynthesis" in window && "SpeechSynthesisUtterance" in window;
  },
  listen(update, fail, end) {
    const browser = window as SpeechWindow;
    const Constructor = browser.SpeechRecognition || browser.webkitSpeechRecognition;
    if (!Constructor) return null;
    const recognition = new Constructor();
    recognition.lang = navigator.language || "en-IN";
    recognition.interimResults = true;
    recognition.continuous = false;
    recognition.onresult = ({ results }) => {
      const values = Array.from({ length: results.length }, (_, i) => results[i][0].transcript);
      update(values.join(" ").trim());
    };
    recognition.onerror = ({ error }) => fail(error);
    recognition.onend = end;
    return recognition;
  },
  speak(answer, end, fail) {
    if (!this.supportsSpeech) return;
    this.stop();
    const speech = new SpeechSynthesisUtterance(answer);
    speech.lang = navigator.language || "en-IN";
    speech.onend = end;
    speech.onerror = fail;
    window.speechSynthesis.speak(speech);
  },
  stop() {
    if (this.supportsSpeech) window.speechSynthesis.cancel();
  },
};

export function useVoice(update: (value: string) => void, adapter = browserVoice) {
  const [state, setState] = useState<VoiceState>("Idle");
  const [error, setError] = useState("");
  const active = useRef<Recognition | null>(null);
  const generation = useRef(0);
  const latest = useRef(update);
  latest.current = update;

  useEffect(() => () => {
    generation.current++;
    active.current?.abort();
    adapter.stop();
  }, [adapter]);

  function fail(message: string) {
    setError(message);
    setState("Error");
  }

  function listen() {
    if (active.current) {
      active.current.stop();
      setState("Transcribing");
      return;
    }
    generation.current++;
    adapter.stop();
    setError("");
    if (!adapter.supportsRecognition) {
      fail("Voice recognition is unavailable in this browser. You can still type your question.");
      return;
    }
    let heard = false;
    let failed = false;
    active.current = adapter.listen(value => {
      heard = Boolean(value);
      latest.current(value);
      setState("Transcribing");
    }, reason => {
      failed = true;
      if (["not-allowed", "service-not-allowed"].includes(reason)) {
        fail("Microphone access was denied. Check browser permissions or type your question.");
      } else if (reason === "no-speech") {
        fail("No speech was detected. Try again or type your question.");
      } else if (reason !== "aborted") {
        fail("Speech transcription failed. Try again or type your question.");
      }
    }, () => {
      active.current = null;
      if (failed) return;
      if (heard) setState("Idle");
      else fail("No speech was detected. Try again or type your question.");
    });
    try {
      if (!active.current) throw new Error("No recognition adapter");
      active.current.start();
      setState("Listening");
    } catch {
      active.current = null;
      fail("Could not start the microphone. You can type your question instead.");
    }
  }

  function stopListening() {
    if (!active.current) return;
    active.current.onresult = null;
    active.current.onend = null;
    active.current.onerror = null;
    active.current.abort();
    active.current = null;
    setState("Idle");
  }

  function speak(answer: string) {
    if (!adapter.supportsSpeech) {
      fail("Spoken playback is unavailable in this browser.");
      return;
    }
    stopListening();
    setError("");
    const current = ++generation.current;
    setState("Speaking");
    adapter.speak(answer, () => {
      if (generation.current === current) setState("Idle");
    }, () => {
      if (generation.current === current) fail("Spoken playback could not start.");
    });
  }

  function stop() {
    generation.current++;
    adapter.stop();
    stopListening();
    setState("Idle");
  }

  return { state, error, listen, stopListening, speak, stop, talking: state === "Speaking",
    recording: state === "Listening" || state === "Transcribing" };
}
