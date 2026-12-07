import { useEffect, useRef, useState } from "react";

import { getRouteMeta, resolveOfficialFormUrl } from "../routes";

interface RoutingCardProps {
  selectedCategory: string;
  reportUrl?: string;
  onClickReport?: () => void;
}

export function RoutingCard({ selectedCategory, reportUrl, onClickReport }: RoutingCardProps) {
  const route = getRouteMeta(selectedCategory);
  const formUrl = resolveOfficialFormUrl(reportUrl);
  const portalCategory = route.portal_category || route.label;

  const [copied, setCopied] = useState(false);
  const [copyError, setCopyError] = useState<string | null>(null);
  const timerRef = useRef<number | null>(null);

  useEffect(() => {
    setCopied(false);
    setCopyError(null);
  }, [selectedCategory]);

  useEffect(() => {
    return () => {
      if (timerRef.current !== null) {
        window.clearTimeout(timerRef.current);
      }
    };
  }, []);

  // FixMyBlock does NOT call a 311 submission API, submit forms, create accounts,
  // or store credentials/contact details. Link-out + clipboard copy only.
  async function handleCopyCategory() {
    setCopyError(null);
    try {
      if (!navigator.clipboard?.writeText) {
        throw new Error("Clipboard API unavailable");
      }
      await navigator.clipboard.writeText(portalCategory);
      setCopied(true);
      if (timerRef.current !== null) {
        window.clearTimeout(timerRef.current);
      }
      timerRef.current = window.setTimeout(() => {
        setCopied(false);
      }, 2000);
    } catch {
      setCopyError(`Copy failed — select "${portalCategory}" manually.`);
    }
  }

  return (
    <section className="card" aria-labelledby="routing-heading">
      <p className="card-kicker">Philly311 routing</p>
      <h2 id="routing-heading" className="card-title">
        Where does it go?
      </h2>

      <div className="routing-grid">
        <div className="routing-pair">
          <div>
            <div className="metric-label">311 Portal Category</div>
            <div className="metric-value">{portalCategory}</div>
          </div>
          <div>
            <div className="metric-label">311 Service Type</div>
            <div className="metric-value">{route.service_name}</div>
          </div>
          <div>
            <div className="metric-label">Responsible Agency</div>
            <div className="metric-value">{route.agency}</div>
          </div>
        </div>

        <p style={{ margin: 0 }}>{route.what_happens_next}</p>

        <div>
          <div className="linkout-actions">
            <a
              className="official-cta"
              href={formUrl}
              target="_blank"
              rel="noopener noreferrer"
              onClick={onClickReport}
            >
              Report to Philly 311 →
            </a>
            <button type="button" className="btn" onClick={() => void handleCopyCategory()}>
              {copied ? "Copied ✓" : "Copy category name"}
            </button>
            <a
              className="guidance-link"
              href={route.official_url}
              target="_blank"
              rel="noopener noreferrer"
            >
              City service guidance →
            </a>
          </div>
          <p className="muted" style={{ margin: "0.45rem 0 0" }}>
            The 311 form can&apos;t be pre-filled — copy the category name and paste it into the
            form.
          </p>
          {copyError ? (
            <p className="alert alert--warning" role="alert" style={{ marginTop: "0.45rem" }}>
              {copyError}
            </p>
          ) : null}
          <p className="muted" style={{ margin: "0.35rem 0 0" }}>
            FixMyBlock does not file this report for you. You&apos;ll finish it on the city&apos;s
            own form — that&apos;s where your report becomes official.
          </p>
        </div>
      </div>
    </section>
  );
}
