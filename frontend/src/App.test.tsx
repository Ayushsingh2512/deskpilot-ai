import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, renderHook, screen, waitFor, act } from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";
import { App, CitationCard } from "./App";
import { api } from "./api";
import { browserVoice, useVoice, type VoiceAdapter } from "./speech";
import type { Answer } from "./types";

const example: Answer = {
  conversation_id: "a".repeat(32), answer: "Work remotely up to two days per week.",
  citations: [{ chunk_id: "HR-03:1", title: "Work From Home Policy", section: "3.1 Weekly limit",
    version: "2.3", excerpt: "Employees may work remotely up to two days per week.", document_id: "HR-03" }],
  status: "answered", activity: ["Searching company policies", "Response ready"], intent: "policy", tools: [],
};

function open() {
  vi.spyOn(api, "session").mockResolvedValue({ employee_id: "E102", company: "NovaTech Solutions" });
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  render(<QueryClientProvider client={client}><App /></QueryClientProvider>);
}

afterEach(() => vi.restoreAllMocks());

it("returns to a clean sign-in form on logout and shows real sign-in failures", async () => {
  vi.spyOn(api, "logout").mockResolvedValue(undefined);
  vi.spyOn(api, "login").mockRejectedValue(new Error("Incorrect credentials."));
  open();
  fireEvent.click(await screen.findByRole("button", { name: "Sign out" }));
  const demo = await screen.findByRole("button", { name: "Use E102" });
  expect(screen.queryByRole("alert")).toBeNull();
  fireEvent.click(demo);
  fireEvent.click(screen.getByRole("button", { name: "Sign in" }));
  expect(await screen.findByRole("alert")).toHaveTextContent("Incorrect credentials.");
});

it("follows recognition, the pending voice request, and answer playback", async () => {
  let finish!: (answer: Answer) => void;
  const chat = vi.spyOn(api, "chat").mockReturnValue(new Promise(resolve => { finish = resolve; }));
  vi.spyOn(browserVoice, "supportsRecognition", "get").mockReturnValue(true);
  vi.spyOn(browserVoice, "supportsSpeech", "get").mockReturnValue(true);
  const listen = vi.spyOn(browserVoice, "listen").mockReturnValue({
    start: vi.fn(), stop: vi.fn(), abort: vi.fn(), lang: "en", continuous: false,
    interimResults: true, onresult: null, onerror: null, onend: null,
  });
  vi.spyOn(browserVoice, "stop").mockImplementation(() => {});
  const speak = vi.spyOn(browserVoice, "speak").mockImplementation(() => {});
  open();
  const assistant = await screen.findByRole("region", { name: "Voice assistant" });
  expect(assistant).toHaveAttribute("data-mode", "Idle");
  fireEvent.click(screen.getByRole("button", { name: "Use microphone" }));
  expect(assistant).toHaveAttribute("data-mode", "Listening");
  const [update, , end] = listen.mock.calls[0];
  act(() => { update("Can I work remotely?"); end(); });
  expect(screen.getByRole("textbox")).toHaveValue("Can I work remotely?");
  fireEvent.click(screen.getByRole("button", { name: "Send message" }));
  expect(chat).toHaveBeenCalledWith("Can I work remotely?", undefined, "voice");
  expect(assistant).toHaveAttribute("data-mode", "Thinking");
  await act(async () => finish(example));
  expect(assistant).toHaveAttribute("data-mode", "Thinking");
  act(() => speak.mock.calls[0][3]());
  expect(assistant).toHaveAttribute("data-mode", "Speaking");
  expect(speak.mock.calls[0][0]).toBe(example.answer);
  act(() => speak.mock.calls[0][1]());
  expect(assistant).toHaveAttribute("data-mode", "Idle");
  fireEvent.click(screen.getByRole("button", { name: "Replay answer" }));
  act(() => speak.mock.calls[1][3]());
  expect(assistant).toHaveAttribute("data-mode", "Speaking");
  fireEvent.click(screen.getByRole("button", { name: "Stop speaking" }));
  act(() => speak.mock.calls[1][3]());
  expect(assistant).toHaveAttribute("data-mode", "Idle");
});

it("fills and focuses the composer with each starter without automatically sending", async () => {
  const chat = vi.spyOn(api, "chat").mockResolvedValue(example);
  open();
  const questions = [
    "What is the annual leave policy?",
    "How many leave days do I have left?",
    "What is the VPN access procedure?",
  ];
  const box = await screen.findByRole("textbox", { name: "Ask DeskPilot" });
  for (const question of questions) {
    fireEvent.click(screen.getByRole("button", { name: "Use question: " + question }));
    expect(box).toHaveValue(question);
    expect(box).toHaveFocus();
    expect(chat).not.toHaveBeenCalled();
  }
  fireEvent.click(screen.getByRole("button", { name: "Send message" }));
  await screen.findByText(example.answer);
  expect(chat).toHaveBeenCalledWith(questions[2], undefined, "text");
});

it("does not invent citation metadata or offer an unavailable policy link", () => {
  const openPolicy = vi.fn();
  render(<CitationCard value={{ chunk_id: "HR-01:1", title: "Annual Leave Policy" }} openPolicy={openPolicy} />);
  fireEvent.click(screen.getByText("Annual Leave Policy"));
  expect(screen.getByText("No excerpt provided.")).toBeVisible();
  expect(screen.queryByRole("button", { name: "Open policy" })).toBeNull();
  fireEvent.click(screen.getByText("Annual Leave Policy"));
  expect(screen.getByText("Annual Leave Policy").closest("details")).not.toHaveAttribute("open");
});

it("submits typed questions, renders an answer and opens citation text", async () => {
  const chat = vi.spyOn(api, "chat").mockResolvedValue(example);
  open();
  const box = await screen.findByRole("textbox", { name: "Ask DeskPilot" });
  fireEvent.change(box, { target: { value: "How many days can I work from home?" } });
  fireEvent.click(screen.getByRole("button", { name: "Send message" }));
  expect(await screen.findByText(example.answer)).toBeInTheDocument();
  expect(chat).toHaveBeenCalledWith("How many days can I work from home?", undefined, "text");
  fireEvent.click(screen.getByText("Work From Home Policy"));
  expect(screen.getByText(example.citations[0].excerpt!).closest("details")).toHaveAttribute("open");
});

it("requires a second submission to confirm a ticket", async () => {
  const chat = vi.spyOn(api, "chat")
    .mockResolvedValueOnce({ ...example, citations: [], status: "pending", answer: "Draft ticket · Hardware" })
    .mockResolvedValueOnce({ ...example, citations: [], answer: "Your ticket IT-0042 has been created.", tools: ["create_ticket"] });
  open();
  fireEvent.change(await screen.findByRole("textbox", { name: "Ask DeskPilot" }), { target: { value: "My laptop is broken. Create a support ticket." } });
  fireEvent.click(screen.getByRole("button", { name: "Send message" }));
  const confirm = await screen.findByRole("button", { name: "Confirm ticket" });
  expect(chat).toHaveBeenCalledTimes(1);
  fireEvent.click(confirm);
  expect(await screen.findByText("Your ticket IT-0042 has been created.")).toBeInTheDocument();
  expect(chat).toHaveBeenLastCalledWith("Confirm ticket", example.conversation_id, "text");
});

it("restores the unsent question after an API failure", async () => {
  vi.spyOn(api, "chat").mockRejectedValue(new Error("Database unavailable."));
  open();
  fireEvent.change(await screen.findByRole("textbox", { name: "Ask DeskPilot" }), { target: { value: "Check my leave." } });
  fireEvent.click(screen.getByRole("button", { name: "Send message" }));
  expect(await screen.findByRole("alert")).toHaveTextContent("Database unavailable.");
  expect(screen.getByRole("textbox", { name: "Ask DeskPilot" })).toHaveValue("Check my leave.");
});

it("provides a text fallback when recognition is unavailable", async () => {
  open();
  fireEvent.click(await screen.findByRole("button", { name: "Use microphone" }));
  expect(await screen.findByRole("alert")).toHaveTextContent("You can still type");
  expect(screen.getByRole("textbox", { name: "Ask DeskPilot" })).toHaveFocus();
});

it("tracks recognition, transcript, denied permission and playback states", async () => {
  const transcript = vi.fn();
  let update: (value: string) => void = () => {};
  let fail: (value: string) => void = () => {};
  let end: () => void = () => {};
  let playbackEnd: () => void = () => {};
  const adapter: VoiceAdapter = {
    supportsRecognition: true, supportsSpeech: true,
    listen(onUpdate, onFail, onEnd) {
      update = onUpdate; fail = onFail; end = onEnd;
      return { start: vi.fn(), stop: vi.fn(), abort: vi.fn(), lang: "en", continuous: false,
        interimResults: true, onresult: null, onerror: null, onend: null };
    },
    speak(_answer, callback, _fail, start) { playbackEnd = callback; start(); },
    stop: vi.fn(),
  };
  const { result } = renderHook(() => useVoice(transcript, adapter));
  act(() => result.current.listen());
  expect(result.current.state).toBe("Listening");
  act(() => update("Check leave"));
  expect(transcript).toHaveBeenCalledWith("Check leave");
  expect(result.current.state).toBe("Transcribing");
  act(() => end());
  expect(result.current.state).toBe("Idle");
  act(() => result.current.listen());
  act(() => fail("not-allowed"));
  expect(result.current.error).toMatch(/denied/);
  act(() => end());
  act(() => result.current.speak("Sanitized answer"));
  expect(result.current.state).toBe("Speaking");
  act(() => playbackEnd());
  await waitFor(() => expect(result.current.state).toBe("Idle"));
});


it("offers escalation and submits only the reviewed edited ticket", async () => {
  const draft = { category: "VPN" as const, title: "VPN error", description: "Connection failed." };
  const chat = vi.spyOn(api, "chat")
    .mockResolvedValueOnce({ ...example, citations: [], status: "unknown", answer: "No matching policy.", ticket_offer: true })
    .mockResolvedValueOnce({ ...example, citations: [], status: "pending", answer: "Review the draft.", ticket_draft: draft, draft_id: "draft-1" })
    .mockResolvedValueOnce({ ...example, citations: [], answer: "Your ticket IT-0042 has been created.", tools: ["create_ticket"] });
  open();
  fireEvent.change(await screen.findByRole("textbox", { name: "Ask DeskPilot" }), { target: { value: "My VPN has failed." } });
  fireEvent.click(screen.getByRole("button", { name: "Send message" }));
  fireEvent.click(await screen.findByRole("button", { name: "Create IT ticket" }));
  const title = await screen.findByRole("textbox", { name: "Title" });
  fireEvent.change(title, { target: { value: "VPN connection error 123" } });
  expect(chat).toHaveBeenCalledTimes(2);
  fireEvent.click(screen.getByRole("button", { name: "Confirm ticket" }));
  expect(await screen.findByText("Your ticket IT-0042 has been created.")).toBeInTheDocument();
  expect(chat).toHaveBeenLastCalledWith("Confirm ticket", example.conversation_id, "text", { ...draft, title: "VPN connection error 123" }, "draft-1");
});
