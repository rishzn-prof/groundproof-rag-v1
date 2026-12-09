import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "GroundProof - citation-grounded cybersecurity assistant",
  description: "OWASP-only hybrid-search RAG with evidence citations, safe abstention and a prompt-injection guardrail.",
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en">
      <body>{children}</body>
    </html>
  );
}