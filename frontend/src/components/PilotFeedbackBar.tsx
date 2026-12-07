import { useEffect, useState } from "react";

import { ApiClientError, submitPilotFeedback } from "../api";
import type { ApiMode, PilotVerdict } from "../types";

const PARTICIPANT_ID_PATTERN = /^P(0[1-9]|1[0-9]|20)$/;

interface PilotFeedbackBarProps {
  apiMode: ApiMode;
  apiBaseUrl?: string;
  sourceMode: "demo" | "upload" | "text";
  topCategory: string;
  selectedCategory: string;
  modelVersion: string;
  clicked311: boolean;
  caseKey: number;
}

function sanitizeTableCell(text: string): string {
  return text.replace(/[|\r\n]+/g, " ").trim();
}

export function buildPilotMarkdownRow(params: {
  participantId: string | null;
  modelVersion: string;
  sourceMode: "demo" | "upload" | "text";
  topCategory: string;
  verdict: PilotVerdict;
  selectedCategory: string;
  clicked311: boolean;
  note: string | null;
}): string {
  const dateStr = new Date().toISOString().slice(0, 10);
  const pid = params.participantId ?? "-";
  const sourceLabel = params.sourceMode === "upload" ? "own" : params.sourceMode;
  const noteCell = params.note ? sanitizeTableCell(params.note) : "-";
  return (
    `| ${dateStr} | ${pid} | ${params.modelVersion} | ${sourceLabel} | ` +
    `${params.topCategory} | ${params.verdict} | ${params.selectedCategory} | ` +
    `${params.clicked311 ? "yes" : "no"} | ${noteCell} |`
  );
}

export function PilotFeedbackBar({
  apiMode,
  apiBaseUrl,
  sourceMode,
  topCategory,
  selectedCategory,
  modelVersion,
  clicked311,
  caseKey,
}: PilotFeedbackBarProps) {
  const [participantId, setParticipantId] = useState("");
  const [note, setNote] = useState("");
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [confirmation, setConfirmation] = useState<string | null>(null);
  const [fallbackRow, setFallbackRow] = useState<string | null>(null);

  useEffect(() => {
    setNote("");
    setError(null);
    setConfirmation(null);
    setFallbackRow(null);
  }, [caseKey]);

  async function copyRowToClipboard(row: string): Promise<boolean> {
    try {
      if (!navigator.clipboard?.writeText) {
        return false;
      }
      await navigator.clipboard.writeText(row);
      return true;
    } catch {
      return false;
    }
  }

  async function handleSubmit(verdict: PilotVerdict) {
    setError(null);
    setConfirmation(null);
    setFallbackRow(null);

    const trimmedId = participantId.trim();
    if (trimmedId && !PARTICIPANT_ID_PATTERN.test(trimmedId)) {
      setError("Use anonymous pilot IDs P01–P20 (no names).");
      return;
    }

    const trimmedNote = note.trim();
    const row = buildPilotMarkdownRow({
      participantId: trimmedId || null,
      modelVersion,
      sourceMode,
      topCategory,
      verdict,
      selectedCategory,
      clicked311,
      note: trimmedNote || null,
    });

    if (apiMode !== "live") {
      const copied = await copyRowToClipboard(row);
      setFallbackRow(row);
      setConfirmation(
        copied
          ? "Saved demo mode — copied feedback log row for docs/pilot/feedback-log.md."
          : "Saved demo mode — copy the feedback log row below into docs/pilot/feedback-log.md.",
      );
      return;
    }

    setIsSubmitting(true);
    try {
      const resp = await submitPilotFeedback(
        {
          participant_id: trimmedId || null,
          source_mode: sourceMode,
          top_category: topCategory,
          selected_category: selectedCategory,
          verdict,
          clicked_311: clicked311,
          note: trimmedNote || null,
        },
        apiBaseUrl,
      );
      const persistNote = resp.persisted ? "saved to pilot log" : "recorded in session";
      const top3Note = resp.top3_saved ? " Top-3 choice saved." : "";
      setConfirmation(`Recorded (${resp.feedback_id}, ${persistNote}).${top3Note}`);
      setFallbackRow(row);
    } catch (err) {
      const message =
        err instanceof ApiClientError
          ? err.userMessage
          : "Could not reach the pilot API — copy the feedback log row below instead.";
      await copyRowToClipboard(row);
      setFallbackRow(row);
      setError(message);
    } finally {
      setIsSubmitting(false);
    }
  }

  return (
    <section className="card pilot-card" aria-labelledby="pilot-heading">
      <p className="card-kicker">Stage 11 pilot check-in (optional)</p>
      <h2 id="pilot-heading" className="card-title">
        Was the top category right?
      </h2>
      <p className="muted" style={{ margin: "0 0 0.65rem" }}>
        Records category correctness and 311 click-throughs only — no names, photos, or GPS
        coordinates.
      </p>

      <div className="pilot-fields">
        <label className="pilot-field">
          <span className="sr-only">Anonymous pilot participant ID (optional)</span>
          <input
            type="text"
            className="text-input pilot-id-input"
            value={participantId}
            onChange={(event) => setParticipantId(event.target.value)}
            placeholder="P01–P20 (optional)"
            aria-label="Anonymous pilot participant ID"
            maxLength={24}
          />
        </label>
        <label className="pilot-field pilot-field--note">
          <span className="sr-only">Optional pilot note</span>
          <input
            type="text"
            className="text-input"
            value={note}
            onChange={(event) => setNote(event.target.value)}
            placeholder="Optional usability note (no personal info)"
            aria-label="Optional pilot note"
            maxLength={240}
          />
        </label>
      </div>

      <div className="pilot-actions" role="group" aria-label="Was the top category right?">
        <button
          type="button"
          className="btn btn-primary"
          disabled={isSubmitting}
          onClick={() => void handleSubmit("yes")}
        >
          Yes
        </button>
        <button
          type="button"
          className="btn"
          disabled={isSubmitting}
          onClick={() => void handleSubmit("no")}
        >
          No
        </button>
        <button
          type="button"
          className="btn"
          disabled={isSubmitting}
          onClick={() => void handleSubmit("not_sure")}
        >
          Not sure
        </button>
        {fallbackRow ? (
          <button
            type="button"
            className="btn"
            onClick={() => void copyRowToClipboard(fallbackRow)}
          >
            Copy log row
          </button>
        ) : null}
      </div>

      {error ? (
        <p className="alert alert--warning" role="alert" style={{ marginTop: "0.6rem" }}>
          {error}
        </p>
      ) : null}

      {confirmation ? (
        <p className="pilot-status" role="status">
          {confirmation}
        </p>
      ) : null}

      {fallbackRow ? (
        <pre className="pilot-row-preview" aria-label="Pilot markdown log row">
          {fallbackRow}
        </pre>
      ) : null}
    </section>
  );
}
