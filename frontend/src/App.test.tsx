// @vitest-environment jsdom
import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, expect, test, vi } from "vitest";

import { App } from "./App";

afterEach(() => {
  cleanup();
  vi.restoreAllMocks();
});

test("renders Saved demo only badge and demo data when API is down", async () => {
  vi.stubGlobal("fetch", vi.fn().mockRejectedValue(new TypeError("Connection refused")));

  render(<App apiBaseUrl="http://127.0.0.1:8000" />);

  expect(screen.getByRole("heading", { level: 1 }).textContent).toBe("FixMyBlock — Philly");
  await waitFor(() => {
    expect(screen.getByTestId("api-status-badge").textContent).toContain("Saved demo only");
  });
  expect(screen.getByText(/Showing saved demo cases — live API not connected/)).toBeTruthy();
  expect(screen.getByText(/Median 24\.1 days/)).toBeTruthy();
});

test("renders Live API: connected badge when /health responds", async () => {
  const fetchMock = vi.fn().mockResolvedValue(
    new Response(
      JSON.stringify({
        status: "ok",
        model: "ViT-B-32",
        model_version: "clip-ViT-B-32-zero-shot-prompts-v1",
        db: "ok",
        model_ready: true,
      }),
      { status: 200, headers: { "Content-Type": "application/json" } },
    ),
  );
  vi.stubGlobal("fetch", fetchMock);

  render(<App apiBaseUrl="http://127.0.0.1:8000" />);

  await waitFor(() => {
    expect(screen.getByTestId("api-status-badge").textContent).toContain("Live API: connected");
  });
});

test("tapping Top-2 updates Routing and WaitTime cards", async () => {
  render(<App initialMode="demo" initialDemoId="pothole-woodland" />);

  expect(screen.getAllByText("Street Defect").length).toBeGreaterThanOrEqual(1);
  const radios = screen.getAllByRole("radio");
  fireEvent.click(radios[1]); // Top-2 for pothole-woodland is Dangerous Sidewalk (sidewalk)

  await waitFor(() => {
    expect(screen.getByRole("heading", { name: "Where does it go?" }).closest("section")?.textContent).toContain(
      "Dangerous Sidewalk",
    );
  });
});

test("rejects photos over 10 MB client-side without a network call", async () => {
  const fetchMock = vi.fn();
  vi.stubGlobal("fetch", fetchMock);

  render(<App initialMode="live" apiBaseUrl="http://127.0.0.1:8000" />);

  const input = screen.getByLabelText("Upload a photo (JPEG or PNG under 10 MB)");
  const oversized = new File([new Uint8Array(16)], "huge.jpg", { type: "image/jpeg" });
  Object.defineProperty(oversized, "size", { value: 11 * 1024 * 1024 });

  fireEvent.change(input, { target: { files: [oversized] } });

  await waitFor(() => {
    expect(screen.getByRole("alert").textContent).toContain("Photo must be under 10 MB.");
  });
  expect(fetchMock).not.toHaveBeenCalled();
});

test("shows independent WaitTime card error without hiding Top-3 or Routing cards", async () => {
  const fetchMock = vi.fn((input: RequestInfo | URL) => {
    const url = String(input);
    if (url.endsWith("/health")) {
      return Promise.resolve(
        new Response(
          JSON.stringify({
            status: "ok",
            model: "ViT-B-32",
            model_version: "clip-ViT-B-32-zero-shot-prompts-v1",
            db: "ok",
            model_ready: true,
          }),
          { status: 200 },
        ),
      );
    }
    if (url.includes("/history")) {
      return Promise.resolve(
        new Response(JSON.stringify({ code: "DATABASE_UNAVAILABLE", detail: "DB down" }), {
          status: 503,
        }),
      );
    }
    if (url.includes("/nearby")) {
      return Promise.resolve(
        new Response(
          JSON.stringify({
            available: true,
            reason: null,
            same_category: [],
            related_category: [],
            total_count: 0,
            same_category_count: 0,
            related_category_count: 0,
            radius_m: 200,
            days: 90,
            as_of: "2026-11-03T07:46:45+00:00",
            ingested_at: "2026-12-05T02:23:31+00:00",
            window_start: "2026-09-07T00:00:00+00:00",
            window_end: "2026-11-03T07:46:45+00:00",
            coverage_complete: false,
          }),
          { status: 200 },
        ),
      );
    }
    return Promise.reject(new Error(`Unexpected URL: ${url}`));
  });
  vi.stubGlobal("fetch", fetchMock);

  render(<App initialMode="live" apiBaseUrl="http://127.0.0.1:8000" />);

  const radios = screen.getAllByRole("radio");
  fireEvent.click(radios[1]);

  await waitFor(() => {
    expect(screen.getByText("Wait time unavailable right now — try again.")).toBeTruthy();
  });
  expect(screen.getByRole("heading", { name: "Where does it go?" })).toBeTruthy();
  expect(screen.getByText("No similar reports nearby in the last 90 days.")).toBeTruthy();
});

test("text-only fallback matches description + picked location and renders Text match cards", async () => {
  const fetchMock = vi.fn((input: RequestInfo | URL) => {
    const url = String(input);
    if (url.endsWith("/classify/text")) {
      return Promise.resolve(
        new Response(
          JSON.stringify({
            predictions: [
              {
                category: "missed_trash",
                service_name: "Rubbish/Recyclable Material Collection",
                portal_category: "Rubbish Collection",
                agency: "Department of Sanitation",
                match_score: 0.78,
                rank: 1,
              },
              {
                category: "illegal_dumping",
                service_name: "Illegal Dumping",
                portal_category: "Illegal Dumping",
                agency: "Department of Sanitation",
                match_score: 0.14,
                rank: 2,
              },
              {
                category: "vacant_lot",
                service_name: "Maintenance Complaint",
                portal_category: "Vacant Lot Clean Up",
                agency: "Community Life Improvement Program",
                match_score: 0.08,
                rank: 3,
              },
            ],
            top_category: "missed_trash",
            service_name: "Rubbish/Recyclable Material Collection",
            portal_category: "Rubbish Collection",
            agency: "Department of Sanitation",
            what_happens_next:
              "After the scheduled pickup window you can report an eligible missed collection to the city.",
            report_url: "https://iframe.publicstuff.com/#?client_id=242",
            model_version: "clip-ViT-B-32-text-prompts-v1",
            eval_note: "Text match Top-1 100.0% on 20 hand-written descriptions (n=20).",
            eval_n: 20,
            photo_id: null,
            match_mode: "text",
            requires_confirmation: true,
          }),
          { status: 200 },
        ),
      );
    }
    if (url.includes("/history")) {
      return Promise.resolve(
        new Response(
          JSON.stringify({
            window_days: 730,
            as_of: "2026-11-03T07:46:45+00:00",
            ingested_at: "2026-12-05T02:23:31+00:00",
            window_start: "2024-11-03T07:46:45+00:00",
            window_end: "2026-11-03T07:46:45+00:00",
            coverage_complete: true,
            category: "missed_trash",
            service_name: "Rubbish/Recyclable Material Collection",
            zip_code: "19143",
            median_days: 4.5,
            n: 112,
            status: "ok",
            citywide_median_days: 4.1,
            citywide_n: 3000,
          }),
          { status: 200 },
        ),
      );
    }
    if (url.includes("/nearby")) {
      return Promise.resolve(
        new Response(
          JSON.stringify({
            available: true,
            reason: null,
            same_category: [],
            related_category: [],
            total_count: 0,
            same_category_count: 0,
            related_category_count: 0,
            radius_m: 200,
            days: 90,
            as_of: "2026-11-03T07:46:45+00:00",
            ingested_at: "2026-12-05T02:23:31+00:00",
            window_start: "2026-09-07T00:00:00+00:00",
            window_end: "2026-11-03T07:46:45+00:00",
            coverage_complete: false,
          }),
          { status: 200 },
        ),
      );
    }
    return Promise.reject(new Error(`Unexpected URL: ${url}`));
  });
  vi.stubGlobal("fetch", fetchMock);

  render(<App initialMode="live" apiBaseUrl="http://127.0.0.1:8000" />);

  fireEvent.click(screen.getByRole("button", { name: /No photo\? Describe the problem instead/ }));
  const textarea = screen.getByLabelText("What does the problem look like?");
  fireEvent.change(textarea, { target: { value: "Trash truck skipped our block this morning" } });

  // Pick location via the non-WebGL map fallback pin button
  const pinButton = await screen.findByRole("button", { name: /Use Woodland Ave/ });
  fireEvent.click(pinButton);
  fireEvent.click(screen.getByRole("button", { name: "Match category →" }));

  await waitFor(() => {
    expect(screen.getByText(/Text match — based on your description, not a photo/)).toBeTruthy();
  });
  expect(screen.getByRole("heading", { name: "Where does it go?" })).toBeTruthy();
  expect(screen.getByRole("heading", { name: "How long does it usually take?" })).toBeTruthy();
  expect(screen.getByRole("heading", { name: "Was it already reported?" })).toBeTruthy();
  expect(screen.getByText(/Text match Top-1 100\.0%/)).toBeTruthy();
});

test("entering a ZIP in text mode before matching does not fetch stale history", () => {
  const fetchMock = vi.fn();
  vi.stubGlobal("fetch", fetchMock);

  render(<App initialMode="live" apiBaseUrl="http://127.0.0.1:8000" />);

  fireEvent.click(screen.getByRole("button", { name: /No photo\? Describe the problem instead/ }));
  fireEvent.click(screen.getByRole("button", { name: "Use ZIP" }));

  expect(fetchMock).not.toHaveBeenCalled();
  expect(screen.getByText(/ZIP 19143/)).toBeTruthy();
});
