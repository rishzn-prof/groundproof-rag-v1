import type { StreamEvent } from "./types";

export const API_URL = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";

/** POST /ask/stream and yield parsed Server-Sent Events as they arrive. */
export async function* askStream(
  question: string,
  framework: string,
  signal?: AbortSignal,
): AsyncGenerator<StreamEvent> {
  const response = await fetch(`${API_URL}/ask/stream`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ question, framework }),
    signal,
  });

  if (response.status === 429) throw new Error("Too many requests — please wait a moment.");
  if (!response.ok || !response.body) throw new Error(`API error (${response.status})`);

  const reader = response.body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";

  while (true) {
    const { value, done } = await reader.read();
    if (done) break;
    buffer += decoder.decode(value, { stream: true });

    let boundary: number;
    while ((boundary = buffer.indexOf("\n\n")) !== -1) {
      const raw = buffer.slice(0, boundary);
      buffer = buffer.slice(boundary + 2);
      let event = "message";
      let data = "";
      for (const line of raw.split("\n")) {
        if (line.startsWith("event: ")) event = line.slice(7).trim();
        else if (line.startsWith("data: ")) data += line.slice(6);
      }
      if (data) yield { event, data: JSON.parse(data) } as StreamEvent;
    }
  }
}

export async function fetchStats(): Promise<{ total_chunks: number; by_framework: Record<string, number> } | null> {
  try {
    const response = await fetch(`${API_URL}/sources`);
    return response.ok ? await response.json() : null;
  } catch {
    return null;
  }
}
