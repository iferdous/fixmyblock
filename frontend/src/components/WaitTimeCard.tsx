import { formatCategoryLabel, formatMedianDays, formatShortDate } from "../routes";
import type { WaitTimeResponse } from "../types";

interface WaitTimeCardProps {
  history: WaitTimeResponse | null;
  hasZipLocation: boolean;
  isLoading: boolean;
  error: string | null;
  onRetry: () => void;
}

export function WaitTimeCard({
  history,
  hasZipLocation,
  isLoading,
  error,
  onRetry,
}: WaitTimeCardProps) {
  return (
    <section className="card" aria-labelledby="wait-time-heading">
      <p className="card-kicker">Historical time to close</p>
      <h2 id="wait-time-heading" className="card-title">
        How long does it usually take?
      </h2>

      {isLoading ? (
        <p className="muted" role="status">
          Checking 730-day Philly311 closure history…
        </p>
      ) : error ? (
        <div className="alert alert--warning" role="alert">
          <p style={{ margin: 0 }}>{error}</p>
          <button type="button" className="btn" style={{ marginTop: "0.5rem" }} onClick={onRetry}>
            Try again
          </button>
        </div>
      ) : !history ? (
        <p className="muted">Select or upload a photo to check closure times.</p>
      ) : !hasZipLocation ? (
        <div>
          <div className="wait-hero">
            <span className="wait-median mono">
              {formatMedianDays(history.citywide_median_days)}
            </span>
            <span className="wait-sample">
              citywide median, based on{" "}
              <span className="mono">{history.citywide_n.toLocaleString()}</span> closed reports
            </span>
          </div>
          <p className="muted" style={{ margin: "0 0 0.35rem" }}>
            Share a location or ZIP code above to check the median in your neighborhood.
          </p>
          <p className="muted" style={{ margin: 0 }}>
            Window: last 2 years (<span className="mono">{history.window_days} days</span>) · Data as
            of <span className="mono">{formatShortDate(history.as_of)}</span>
          </p>
        </div>
      ) : history.status === "ok" && history.median_days !== null ? (
        <div>
          <div className="wait-hero">
            <span className="wait-median mono">Median {formatMedianDays(history.median_days)}</span>
            <span className="wait-sample">
              based on <span className="mono">{history.n.toLocaleString()}</span> closed reports in{" "}
              <span className="mono">{history.zip_code}</span>
            </span>
          </div>
          {history.citywide_median_days !== null ? (
            <p className="muted" style={{ margin: "0 0 0.35rem" }}>
              Citywide comparison for {formatCategoryLabel(history.category)}:{" "}
              <span className="mono">{formatMedianDays(history.citywide_median_days)}</span> (
              <span className="mono">n={history.citywide_n.toLocaleString()}</span>)
            </p>
          ) : null}
          <p className="muted" style={{ margin: 0 }}>
            Window: last 2 years (<span className="mono">{history.window_days} days</span>) · Closed
            reports only · Data as of{" "}
            <span className="mono">{formatShortDate(history.as_of)}</span>
          </p>
        </div>
      ) : (
        <div>
          <p style={{ margin: "0 0 0.45rem" }}>
            Not enough data in this ZIP yet (<span className="mono">n={history.n}</span> closed
            reports in <span className="mono">{history.zip_code ?? "this ZIP"}</span>) —{" "}
            {history.citywide_median_days !== null ? (
              <>
                the citywide median for {formatCategoryLabel(history.category)} is{" "}
                <strong className="mono">{formatMedianDays(history.citywide_median_days)}</strong> (
                <span className="mono">n={history.citywide_n.toLocaleString()}</span>).
              </>
            ) : (
              <>
                the citywide sample is also sparse (<span className="mono">n={history.citywide_n}</span>
                ).
              </>
            )}
          </p>
          <p className="muted" style={{ margin: 0 }}>
            Window: last 2 years (<span className="mono">{history.window_days} days</span>) · Data as
            of <span className="mono">{formatShortDate(history.as_of)}</span>
          </p>
        </div>
      )}
    </section>
  );
}
