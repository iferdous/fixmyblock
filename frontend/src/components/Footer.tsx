import type { DemoCase } from "../types";

interface FooterProps {
  demoCases: DemoCase[];
}

export function Footer({ demoCases }: FooterProps) {
  return (
    <footer className="site-footer">
      <p>
        v1 does not file to 311. It routes and links out. Data:{" "}
        <a
          href="https://opendataphilly.org/datasets/311-service-and-information-requests/"
          target="_blank"
          rel="noopener noreferrer"
        >
          Philly 311 open data (OpenDataPhilly)
        </a>
        .{" "}
        <a
          href="https://github.com/iferdous/FixMyBlock-311/blob/main/docs/privacy.md"
          target="_blank"
          rel="noopener noreferrer"
        >
          Photos: see privacy note
        </a>{" "}
        ·{" "}
        <a
          href="https://github.com/iferdous/FixMyBlock-311"
          target="_blank"
          rel="noopener noreferrer"
        >
          GitHub repository
        </a>
        .
      </p>

      <details>
        <summary>Demo photo licences and attributions ({demoCases.length} Wikimedia Commons photos)</summary>
        <ul className="credits-list">
          {demoCases.map((item) => (
            <li key={item.id}>
              <span className="mono">{item.photo_id}</span>: {item.source_author} (
              <a href={item.licence_url} target="_blank" rel="noopener noreferrer">
                {item.licence_id}
              </a>
              ,{" "}
              <a href={item.source_page} target="_blank" rel="noopener noreferrer">
                source
              </a>
              ) — {item.privacy_note}
            </li>
          ))}
        </ul>
      </details>
    </footer>
  );
}
