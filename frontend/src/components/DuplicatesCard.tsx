import { formatDistance, formatReportedAgo, formatShortDate } from "../routes";
import type { NearbyReport, NearbyResponse } from "../types";

interface DuplicatesCardProps {
  nearby: NearbyResponse | null;
  hasCoordinates: boolean;
  isLoading: boolean;
  error: string | null;
  onRetry: () => void;
}

function ReportList({ title, items }: { title: string; items: NearbyReport[] }) {
  if (items.length === 0) {
    return null;
  }
  return (
    <div className="nearby-group">
      <h4>{title}</h4>
      <ul className="nearby-list">
        {items.map((item) => {
          const isOpen = item.status.toLowerCase() === "open";
          return (
            <li key={item.service_request_id} className="nearby-item">
              <div>
                <strong>{item.service_type || item.service_name}</strong>
                <span
                  className={`nearby-status ${
                    isOpen ? "nearby-status--open" : "nearby-status--closed"
                  }`}
                >
                  {item.status}
                </span>
                <div className="muted">
                  {formatReportedAgo(item.days_ago)} · {formatShortDate(item.requested_datetime)}
                </div>
              </div>
              <span className="mono">{formatDistance(item.distance_m)}</span>
            </li>
          );
        })}
      </ul>
    </div>
  );
}

export function DuplicatesCard({
  nearby,
  hasCoordinates,
  isLoading,
  error,
  onRetry,
}: DuplicatesCardProps) {
  return (
    <section className="card" aria-labelledby="duplicates-heading">
      <p className="card-kicker">Nearby public 311 reports</p>
      <h2 id="duplicates-heading" className="card-title">
        Was it already reported?
      </h2>

      {isLoading ? (
        <p className="muted" role="status">
          Checking public reports within 200 m…
        </p>
      ) : error ? (
        <div className="alert alert--warning" role="alert">
          <p style={{ margin: 0 }}>{error}</p>
          <button type="button" className="btn" style={{ marginTop: "0.5rem" }} onClick={onRetry}>
            Try again
          </button>
        </div>
      ) : !hasCoordinates || !nearby || (!nearby.available && nearby.reason === "no_location") ? (
        <p style={{ margin: 0 }}>Share location to check nearby reports.</p>
      ) : !nearby.available ? (
        <p className="muted" style={{ margin: 0 }}>
          Nearby reports are outside the current public 311 feed coverage (as of{" "}
          <span className="mono">{formatShortDate(nearby.as_of)}</span>).
        </p>
      ) : (
        <div>
          <p style={{ margin: 0, fontWeight: 600 }}>
            {nearby.total_count === 0 ? (
              "No similar reports nearby in the last 90 days."
            ) : (
              <>
                <span className="mono">{nearby.total_count}</span> similar{" "}
                {nearby.total_count === 1 ? "report" : "reports"} within{" "}
                <span className="mono">{nearby.radius_m} m</span> in the last{" "}
                <span className="mono">{nearby.days} days</span>
              </>
            )}
          </p>

          {nearby.coverage_complete === false ? (
            <p className="muted" style={{ margin: "0.35rem 0 0" }}>
              Public 311 feed ends <span className="mono">{formatShortDate(nearby.as_of)}</span>;
              reports filed after that date are not included yet.
            </p>
          ) : null}

          <div className="nearby-groups">
            <ReportList
              title={`Same category (${nearby.same_category_count})`}
              items={nearby.same_category}
            />
            <ReportList
              title={`Related category (${nearby.related_category_count})`}
              items={nearby.related_category}
            />
          </div>
        </div>
      )}
    </section>
  );
}
