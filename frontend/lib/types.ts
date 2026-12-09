export interface Source {
  label: string; // "S1"
  chunk_id: string;
  title: string;
  section: string;
  framework: string;
  identifiers: string[];
  url: string | null;
  publisher: string | null;
  license: string | null;
  retrieved_at: string | null;
  similarity: number | null;
  exact_match: boolean;
  snippet: string;
}

export interface GuardrailInfo {
  blocked: boolean;
  score: number;
  categories: string[];
  reason: string;
  quarantined_chunks?: number;
}

export type MessageStatus = "streaming" | "done" | "blocked" | "abstained" | "error";

export interface ChatMessage {
  id: string;
  role: "user" | "assistant";
  content: string;
  status?: MessageStatus;
  sources?: Source[];
  citedLabels?: string[];
  guardrail?: GuardrailInfo;
  citationOk?: boolean;
}

export type StreamEvent =
  | { event: "guardrail"; data: GuardrailInfo }
  | { event: "sources"; data: { sources: Source[] } }
  | { event: "token"; data: { text: string } }
  | { event: "done"; data: { answer: string; cited_labels: string[]; citation_ok: boolean; output_blocked: boolean } }
  | { event: "blocked"; data: { answer: string; guardrail: GuardrailInfo } }
  | { event: "abstained"; data: { answer: string; guardrail: GuardrailInfo } }
  | { event: "error"; data: { detail: string } };
