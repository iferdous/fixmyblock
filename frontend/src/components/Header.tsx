import { OFFICIAL_311_HOME_URL } from "../routes";
import type { ApiMode } from "../types";

interface HeaderProps {
  apiMode: ApiMode;
}

export function Header({ apiMode }: HeaderProps) {
  const isLive = apiMode === "live";
  const badgeText =
    apiMode === "checking"
      ? "Checking live API…"
      : isLive
        ? "Live API: connected"
        : "Saved demo only";

  return (
    <header className="site-header">
      <div className="header-inner">
        <div className="header-brand">
          <h1>FixMyBlock — Philly</h1>
          <p className="header-pitch">
            Photograph a problem. Get the right 311 category, the usual wait, and whether it was
            already reported.
          </p>
        </div>

        <div className="header-actions">
          <span
            role="status"
            aria-live="polite"
            className={`status-badge ${isLive ? "status-badge--live" : "status-badge--demo"}`}
            data-testid="api-status-badge"
          >
            <span className="status-dot" aria-hidden="true" />
            {badgeText}
          </span>
          <a
            className="header-link"
            href={OFFICIAL_311_HOME_URL}
            target="_blank"
            rel="noopener noreferrer"
          >
            Official Philly 311 →
          </a>
        </div>
      </div>
    </header>
  );
}
