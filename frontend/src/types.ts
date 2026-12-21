export type Channel = "text" | "voice";

export interface Profile {
  employee_id: string;
  company: string;
}

export interface Citation {
  chunk_id: string;
  title?: string | null;
  section?: string | null;
  version?: string | null;
  excerpt?: string | null;
  document_id?: string | null;
}

export interface TicketDraft {
  category: "VPN" | "Hardware" | "Account" | "General";
  title: string;
  description: string;
}

export interface Answer {
  conversation_id: string;
  answer: string;
  status: "answered" | "blocked" | "denied" | "out_of_scope" | "unknown" | "clarify" | "pending" | "unavailable";
  activity: string[];
  citations: Citation[];
  intent: string;
  tools: string[];
  ticket_offer?: boolean;
  ticket_draft?: TicketDraft | null;
  draft_id?: string | null;
  employee_record?: boolean;
}

export interface Ticket {
  ticket_id: string;
  title: string;
  description: string;
  category: string;
  priority: string;
  status: string;
  created_at: string;
  updated_at: string;
}

export interface Policy {
  id: string;
  title: string;
  version: string;
  department: "HR" | "IT";
  effective_date: string;
  body: string;
}
