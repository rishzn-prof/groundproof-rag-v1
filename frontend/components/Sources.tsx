"use client";

import { FRAMEWORK_LABEL } from "@/lib/frameworks";
import type { Source } from "@/lib/types";

export default function Sources({
  sources,
  cited,
  active,
  idPrefix,
}: {
  sources: Source[];
  cited: string[];
  active: string | null;
  idPrefix: string;
}) {
  if (!sources.length) return null;
  return (
    <section className="sources" aria-label="Sources">
      <h4>Sources</h4>
      <ol>
        {sources.map((s) => {
          const isCited = cited.includes(s.label);
          return (
            <li
              key={s.label}
              id={`${idPrefix}-${s.label}`}
              className={`source ${active === s.label ? "active" : ""} ${isCited ? "" : "uncited"}`}
            >
              <span className="badge">{s.label.slice(1)}</span>
              <div className="source-body">
                <div className="source-title">
                  {s.url ? (
                    <a href={s.url} target="_blank" rel="noopener noreferrer">
                      {s.title}
                    </a>
                  ) : (
                    s.title
                  )}
                </div>
                <div className="source-section">§ {s.section}</div>
                <div className="chips">
                  <span className="chip">{FRAMEWORK_LABEL[s.framework] ?? s.framework}</span>
                  {s.exact_match && <span className="chip chip-exact">exact ID match</span>}
                  {s.identifiers.slice(0, 3).map((id) => (
                    <span key={id} className="chip chip-id">{id}</span>
                  ))}
                  {s.similarity !== null && !s.exact_match && <span className="chip">sim {s.similarity.toFixed(2)}</span>}
                  {!isCited && <span className="chip chip-muted">retrieved, not cited</span>}
                </div>
                <details>
                  <summary>Evidence excerpt</summary>
                  <blockquote>{s.snippet}</blockquote>
                  <div className="meta">
                    {s.publisher} · {s.license}
                  </div>
                </details>
              </div>
            </li>
          );
        })}
      </ol>
    </section>
  );
}
