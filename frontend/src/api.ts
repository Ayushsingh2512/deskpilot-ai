import type { Answer, Channel, Policy, Profile, Ticket, TicketDraft } from "./types";

export class ApiError extends Error {
  status: number;

  constructor(message: string, status: number) {
    super(message);
    this.status = status;
  }
}

async function request<T>(path: string, method = "GET", body?: unknown): Promise<T> {
  let response: Response;
  try {
    response = await fetch("/api" + path, {
      method,
      credentials: "same-origin",
      headers: body ? { "Content-Type": "application/json" } : undefined,
      body: body ? JSON.stringify(body) : undefined,
    });
  } catch {
    throw new ApiError("The helpdesk connection failed. Please try again.", 0);
  }
  if (!response.ok) {
    const data = await response.json().catch(() => ({}));
    throw new ApiError(typeof data.detail === "string" ? data.detail : "The helpdesk is temporarily unavailable.", response.status);
  }
  return response.status === 204 ? (undefined as T) : await response.json() as T;
}

export const api = {
  session: () => request<Profile>("/me"),
  login: (employee_id: string, password: string) => request<Profile>("/login", "POST", { employee_id, password }),
  logout: () => request<void>("/logout", "POST"),
  chat: (question: string, conversation_id: string | undefined, channel: Channel, ticket_draft?: TicketDraft, draft_id?: string) =>
    request<Answer>("/chat", "POST", { question, conversation_id, channel, ticket_draft, draft_id }),
  tickets: () => request<Ticket[]>("/tickets"),
  policies: () => request<Policy[]>("/policies"),
};
