import { type ChangeEvent, type FormEvent, useState } from "react";

import { formatCategoryLabel } from "../routes";
import type { DemoCase, LocationContext } from "../types";

interface PhotoInputProps {
  demoCases: DemoCase[];
  activeDemoId: string | null;
  previewUrl: string;
  previewLabel: string;
  previewCaption: string;
  sourceAttribution?: string;
  location: LocationContext | null;
  showLocationPrompt: boolean;
  isClassifying: boolean;
  slowClassify: boolean;
  uploadError: string | null;
  onSelectDemo: (demoCase: DemoCase) => void;
  onSelectFile: (file: File) => void;
  onRetryClassify: () => void;
  onShareGeolocation: () => void;
  onSubmitZip: (zipCode: string) => void;
  onSkipLocation: () => void;
  onSwitchToText?: () => void;
}

export function PhotoInput({
  demoCases,
  activeDemoId,
  previewUrl,
  previewLabel,
  previewCaption,
  sourceAttribution,
  location,
  showLocationPrompt,
  isClassifying,
  slowClassify,
  uploadError,
  onSelectDemo,
  onSelectFile,
  onRetryClassify,
  onShareGeolocation,
  onSubmitZip,
  onSkipLocation,
  onSwitchToText,
}: PhotoInputProps) {
  const [zipDraft, setZipDraft] = useState(location?.zipCode ?? "19143");
  const [zipError, setZipError] = useState<string | null>(null);

  function handleFileChange(event: ChangeEvent<HTMLInputElement>) {
    const file = event.target.files?.[0];
    event.target.value = "";
    if (file) {
      onSelectFile(file);
    }
  }

  function handleZipSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const trimmed = zipDraft.trim();
    if (!/^[0-9]{5}$/.test(trimmed)) {
      setZipError("Enter a 5-digit Philadelphia ZIP code.");
      return;
    }
    setZipError(null);
    onSubmitZip(trimmed);
  }

  return (
    <section className="card" aria-labelledby="photo-input-heading">
      <p className="card-kicker">Step 1 · Choose or upload a photo</p>
      <h2 id="photo-input-heading" className="card-title">
        Try a Philly demo photo or use your own
      </h2>

      <div className="demo-strip" role="group" aria-label="Pre-loaded demo photos">
        {demoCases.map((item) => {
          const active = item.id === activeDemoId;
          return (
            <button
              key={item.id}
              type="button"
              className={`demo-thumb ${active ? "demo-thumb--active" : ""}`}
              aria-pressed={active}
              onClick={() => onSelectDemo(item)}
            >
              <img src={item.photo} alt={item.caption} loading="lazy" />
              <span className="demo-thumb-label">{formatCategoryLabel(item.category)}</span>
            </button>
          );
        })}
      </div>

      <div className="upload-row">
        <label className="file-button file-button--primary">
          <span>Upload a photo</span>
          <input
            type="file"
            accept="image/jpeg,image/png"
            aria-label="Upload a photo (JPEG or PNG under 10 MB)"
            onChange={handleFileChange}
          />
        </label>

        <label className="file-button file-button--secondary">
          <span>Take a photo</span>
          <input
            type="file"
            accept="image/*"
            capture="environment"
            aria-label="Take a photo with your camera"
            onChange={handleFileChange}
          />
        </label>

        <span className="muted">JPEG or PNG, max 10 MB. EXIF metadata is stripped before analysis.</span>
      </div>

      {onSwitchToText ? (
        <div>
          <button type="button" className="mode-switch-link" onClick={onSwitchToText}>
            No photo? Describe the problem instead →
          </button>
        </div>
      ) : null}

      {previewUrl ? (
        <div className="active-photo-preview">
          <img src={previewUrl} alt={previewLabel} />
          <div className="active-photo-meta">
            <p>
              <strong>{previewLabel}</strong>
            </p>
            <p className="muted">{previewCaption}</p>
            {sourceAttribution ? <p className="muted">{sourceAttribution}</p> : null}
            {location ? (
              <p className="muted">
                Location: <span className="mono">{location.label}</span>
              </p>
            ) : (
              <p className="muted">Location skipped — showing citywide wait time only.</p>
            )}
          </div>
        </div>
      ) : null}

      {showLocationPrompt ? (
        <div className="location-panel" role="region" aria-label="Location options">
          <p>
            Share your location so we can check nearby reports and the wait time in your ZIP? (You
            can skip — you&apos;ll still get the category.)
          </p>
          <div className="location-controls">
            <button type="button" className="btn btn--primary" onClick={onShareGeolocation}>
              Share location
            </button>

            <form className="zip-form" onSubmit={handleZipSubmit}>
              <label htmlFor="zip-override-input" className="muted">
                Or ZIP:
              </label>
              <input
                id="zip-override-input"
                className="zip-input"
                inputMode="numeric"
                maxLength={5}
                value={zipDraft}
                onChange={(e) => setZipDraft(e.target.value)}
                aria-label="Philadelphia ZIP code"
              />
              <button type="button" className="btn" onClick={() => handleZipSubmit({ preventDefault() {} } as FormEvent<HTMLFormElement>)}>
                Check ZIP
              </button>
            </form>

            <button type="button" className="btn" onClick={onSkipLocation}>
              Skip
            </button>
          </div>
          {zipError ? <p className="alert alert--warning">{zipError}</p> : null}
        </div>
      ) : null}

      {isClassifying ? (
        <div className="skeleton-card alert--info alert" role="status" aria-live="polite">
          <strong>Reading your photo…</strong>
          {slowClassify ? (
            <p className="muted">Still working — the model runs on CPU, this can take a few seconds.</p>
          ) : null}
        </div>
      ) : null}

      {uploadError ? (
        <div className="alert alert--warning" role="alert">
          <p style={{ margin: 0 }}>{uploadError}</p>
          <button
            type="button"
            className="btn"
            style={{ marginTop: "0.5rem" }}
            onClick={onRetryClassify}
          >
            Try again
          </button>
        </div>
      ) : null}
    </section>
  );
}
