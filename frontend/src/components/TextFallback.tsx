import { type FormEvent, useState } from "react";

import type { LocationContext } from "../types";

interface TextFallbackProps {
  description: string;
  location: LocationContext | null;
  isMatching: boolean;
  apiOffline?: boolean;
  error: string | null;
  onChangeDescription: (value: string) => void;
  onSubmitText: () => void;
  onShareGeolocation: () => void;
  onSubmitZip: (zipCode: string) => void;
  onSwitchToPhoto: () => void;
}

export function TextFallback({
  description,
  location,
  isMatching,
  apiOffline = false,
  error,
  onChangeDescription,
  onSubmitText,
  onShareGeolocation,
  onSubmitZip,
  onSwitchToPhoto,
}: TextFallbackProps) {
  const [zipDraft, setZipDraft] = useState(location?.zipCode ?? "19143");
  const [validationError, setValidationError] = useState<string | null>(null);

  function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (description.trim().length < 3) {
      setValidationError("Describe the problem in at least a few words.");
      return;
    }
    if (!location) {
      setValidationError(
        "Pick a location on the map so we can look up the wait time and nearby reports.",
      );
      return;
    }
    setValidationError(null);
    onSubmitText();
  }

  function handleZipClick() {
    const trimmed = zipDraft.trim();
    if (!/^[0-9]{5}$/.test(trimmed)) {
      setValidationError("Enter a 5-digit Philadelphia ZIP code.");
      return;
    }
    setValidationError(null);
    onSubmitZip(trimmed);
  }

  return (
    <section className="card" aria-labelledby="text-fallback-heading">
      <p className="card-kicker">Step 1 · Text fallback (no photo)</p>
      <h2 id="text-fallback-heading" className="card-title">
        Describe the problem on your block
      </h2>

      {apiOffline ? (
        <p className="alert alert--info" role="note" style={{ marginTop: 0 }}>
          Live API is disconnected — text matching needs the local backend running, or switch back
          to the saved demo photos.
        </p>
      ) : null}

      <form className="text-fallback-form" onSubmit={handleSubmit}>
        <label htmlFor="text-description-input" className="muted">
          What does the problem look like?
        </label>
        <textarea
          id="text-description-input"
          className="text-fallback-input"
          value={description}
          maxLength={500}
          placeholder="There's a huge pothole in front of 1900 Woodland Ave, about a foot wide"
          onChange={(event) => onChangeDescription(event.target.value)}
        />

        <div className="location-panel" role="region" aria-label="Text mode location picker">
          <p>
            Pick a location on the map so we can look up the wait time and nearby reports.
          </p>
          <div className="location-controls">
            <button type="button" className="btn" onClick={onShareGeolocation}>
              Share location
            </button>
            <div className="zip-form">
              <label htmlFor="text-zip-input" className="muted">
                Or ZIP:
              </label>
              <input
                id="text-zip-input"
                className="zip-input"
                inputMode="numeric"
                maxLength={5}
                value={zipDraft}
                onChange={(event) => setZipDraft(event.target.value)}
                aria-label="Philadelphia ZIP code for text mode"
              />
              <button type="button" className="btn" onClick={handleZipClick}>
                Use ZIP
              </button>
            </div>
          </div>
          <p className="muted" style={{ margin: "0.45rem 0 0" }}>
            {location ? (
              <>
                Selected location: <span className="mono">{location.label}</span>
              </>
            ) : (
              "Click anywhere on the map to drop a pin, share location, or enter a ZIP."
            )}
          </p>
        </div>

        <div className="upload-row">
          <button type="submit" className="btn btn--primary" disabled={isMatching}>
            {isMatching ? "Matching description…" : "Match category →"}
          </button>
          <button type="button" className="mode-switch-link" onClick={onSwitchToPhoto}>
            ← Back to photo mode
          </button>
        </div>
      </form>

      {validationError ? (
        <div className="alert alert--warning" role="alert">
          {validationError}
        </div>
      ) : null}

      {error ? (
        <div className="alert alert--warning" role="alert">
          <p style={{ margin: 0 }}>{error}</p>
          <button
            type="button"
            className="btn"
            style={{ marginTop: "0.5rem" }}
            onClick={onSubmitText}
          >
            Try again
          </button>
        </div>
      ) : null}
    </section>
  );
}
