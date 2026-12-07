// @vitest-environment jsdom
import { act, cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, expect, test, vi } from "vitest";

import { DuplicatesCard } from "./DuplicatesCard";
import { PilotFeedbackBar } from "./PilotFeedbackBar";
import { RoutingCard } from "./RoutingCard";
import { TopThreeCard } from "./TopThreeCard";
import { WaitTimeCard } from "./WaitTimeCard";
import type { ClassifyResponse, NearbyResponse, WaitTimeResponse } from "../types";

afterEach(() => {
  cleanup();
});

const SAMPLE_CLASSIFY: ClassifyResponse = {
  predictions: [
    {
      category: "pothole",
      service_name: "Street Defect",
      agency: "Department of Streets",
      match_score: 0.72,
      rank: 1,
    },
    {
      category: "sidewalk",
      service_name: "Dangerous Sidewalk",
      agency: "Department of Streets",
      match_score: 0.21,
      rank: 2,
    },
    {
      category: "abandoned_vehicle",
      service_name: "Abandoned Vehicle",
      agency: "Philadelphia Police Department",
      match_score: 0.07,
      rank: 3,
    },
  ],
  top_category: "pothole",
  service_name: "Street Defect",
  agency: "Department of Streets",
  what_happens_next: "Streets reviews the location.",
  model_version: "clip-ViT-B-32-zero-shot-prompts-v1",
  eval_note: "Top-1 90.0% on the locked Commons test set (n=30).",
  eval_n: 30,
  photo_id: "PUB-61002",
  requires_confirmation: true,
};

const BASE_HISTORY: WaitTimeResponse = {
  window_days: 730,
  as_of: "2026-11-03T07:46:45+00:00",
  ingested_at: "2026-12-05T02:23:31+00:00",
  window_start: "2024-11-03T07:46:45+00:00",
  window_end: "2026-11-03T07:46:45+00:00",
  coverage_complete: true,
  category: "pothole",
  service_name: "Street Defect",
  zip_code: "19143",
  median_days: 24.14,
  n: 328,
  status: "ok",
  citywide_median_days: 12.04,
  citywide_n: 8988,
};

test("TopThreeCard displays decimal match scores, Top-1 large, and tap-to-pick", () => {
  const onSelect = vi.fn();
  render(
    <TopThreeCard
      classify={SAMPLE_CLASSIFY}
      selectedCategory="pothole"
      onSelectCategory={onSelect}
    />,
  );

  const radios = screen.getAllByRole("radio");
  expect(radios).toHaveLength(3);
  expect(radios[0].className).toContain("prediction-item--top");
  expect(radios[0].textContent).toContain("match score 0.72");
  expect(radios[0].textContent).not.toContain("%");
  expect(screen.queryByRole("alert")).toBeNull();

  fireEvent.click(radios[1]);
  expect(onSelect).toHaveBeenCalledWith("sidewalk");
});

test("TopThreeCard warns in review accent when Top-1 score is below 0.50", () => {
  const uncertain: ClassifyResponse = {
    ...SAMPLE_CLASSIFY,
    predictions: [
      { ...SAMPLE_CLASSIFY.predictions[0], match_score: 0.44 },
      { ...SAMPLE_CLASSIFY.predictions[1], match_score: 0.36 },
      { ...SAMPLE_CLASSIFY.predictions[2], match_score: 0.2 },
    ],
  };

  render(
    <TopThreeCard classify={uncertain} selectedCategory="pothole" onSelectCategory={vi.fn()} />,
  );

  const alert = screen.getByRole("alert");
  expect(alert.textContent).toContain("The model isn't sure");
  expect(alert.textContent).toContain("pick the one that looks right");
});

test("WaitTimeCard shows ZIP median with n when n >= 10 and citywide fallback when n < 10", () => {
  const { rerender } = render(
    <WaitTimeCard
      history={BASE_HISTORY}
      hasZipLocation={true}
      isLoading={false}
      error={null}
      onRetry={vi.fn()}
    />,
  );

  expect(screen.getByText(/Median 24\.1 days/)).toBeTruthy();
  expect(screen.getByText(/based on/i).textContent).toContain("328");
  expect(screen.getByText(/based on/i).textContent).toContain("19143");

  rerender(
    <WaitTimeCard
      history={{ ...BASE_HISTORY, n: 8, median_days: null, status: "not_enough_data", zip_code: "19127" }}
      hasZipLocation={true}
      isLoading={false}
      error={null}
      onRetry={vi.fn()}
    />,
  );

  expect(screen.getByText(/Not enough data in this ZIP yet/)).toBeTruthy();
  expect(screen.getByText(/citywide median/i).textContent).toContain("12.0 days");
  expect(screen.getByText(/citywide median/i).textContent).toContain("8,988");
});

test("DuplicatesCard never shows fake 0 nearby when location is missing", () => {
  const noLoc: NearbyResponse = {
    available: false,
    reason: "no_location",
    same_category: [],
    related_category: [],
    total_count: 0,
    same_category_count: 0,
    related_category_count: 0,
    radius_m: 200,
    days: 90,
    as_of: null,
    ingested_at: null,
    window_start: null,
    window_end: null,
    coverage_complete: null,
  };

  render(
    <DuplicatesCard
      nearby={noLoc}
      hasCoordinates={false}
      isLoading={false}
      error={null}
      onRetry={vi.fn()}
    />,
  );

  expect(screen.getByText("Share location to check nearby reports.")).toBeTruthy();
  expect(screen.queryByText(/0 nearby/i)).toBeNull();
});

test("RoutingCard shows portal category, copy button with 2s Copied state, and non-filing honesty copy", async () => {
  vi.useFakeTimers();
  const writeText = vi.fn().mockResolvedValue(undefined);
  Object.defineProperty(navigator, "clipboard", {
    configurable: true,
    value: { writeText },
  });

  render(<RoutingCard selectedCategory="abandoned_vehicle" />);
  expect(screen.getByText("Philadelphia Police Department")).toBeTruthy();
  expect(screen.getByText("Abandoned Automobile")).toBeTruthy();
  expect(screen.getByText(/FixMyBlock does not file this report for you/)).toBeTruthy();

  const reportLink = screen.getByRole("link", { name: /Report to Philly 311/ });
  expect(reportLink.getAttribute("href")).toBe("https://iframe.publicstuff.com/#?client_id=242");
  expect(reportLink.getAttribute("target")).toBe("_blank");

  const copyBtn = screen.getByRole("button", { name: "Copy category name" });
  await act(async () => {
    fireEvent.click(copyBtn);
    await Promise.resolve();
  });
  expect(writeText).toHaveBeenCalledWith("Abandoned Automobile");
  expect(screen.getByRole("button", { name: "Copied ✓" })).toBeTruthy();

  await act(async () => {
    vi.advanceTimersByTime(2050);
  });
  expect(screen.getByRole("button", { name: "Copy category name" })).toBeTruthy();
  vi.useRealTimers();
});

test("PilotFeedbackBar rejects non-anonymous IDs and sends live /pilot/feedback payload", async () => {
  const fetchMock = vi.fn().mockResolvedValue(
    new Response(
      JSON.stringify({
        recorded: true,
        feedback_id: "fb-9",
        persisted: true,
        top3_saved: true,
      }),
      { status: 200 },
    ),
  );
  vi.stubGlobal("fetch", fetchMock);

  render(
    <PilotFeedbackBar
      apiMode="live"
      apiBaseUrl="http://127.0.0.1:8000"
      sourceMode="upload"
      topCategory="pothole"
      selectedCategory="sidewalk"
      modelVersion="clip-ViT-B-32-zero-shot-prompts-v1"
      clicked311={true}
      caseKey={1}
    />,
  );

  const idInput = screen.getByLabelText("Anonymous pilot participant ID");
  fireEvent.change(idInput, { target: { value: "Ismam" } });
  fireEvent.click(screen.getByRole("button", { name: "No" }));

  expect(screen.getByRole("alert").textContent).toContain("P01–P20");
  expect(fetchMock).not.toHaveBeenCalled();

  fireEvent.change(idInput, { target: { value: "P07" } });
  fireEvent.change(screen.getByLabelText("Optional pilot note"), {
    target: { value: "sidewalk sunken" },
  });

  await act(async () => {
    fireEvent.click(screen.getByRole("button", { name: "No" }));
  });

  expect(fetchMock).toHaveBeenCalledTimes(1);
  const [, init] = fetchMock.mock.calls[0] as [string, RequestInit];
  expect(JSON.parse(String(init.body))).toEqual({
    participant_id: "P07",
    source_mode: "upload",
    top_category: "pothole",
    selected_category: "sidewalk",
    verdict: "no",
    clicked_311: true,
    note: "sidewalk sunken",
  });
  expect(screen.getByRole("status").textContent).toContain("Top-3 choice saved.");
  vi.unstubAllGlobals();
});

test("PilotFeedbackBar copies formatted markdown row in saved demo mode", async () => {
  const writeText = vi.fn().mockResolvedValue(undefined);
  Object.defineProperty(navigator, "clipboard", {
    configurable: true,
    value: { writeText },
  });

  render(
    <PilotFeedbackBar
      apiMode="demo"
      sourceMode="demo"
      topCategory="graffiti"
      selectedCategory="graffiti"
      modelVersion="clip-ViT-B-32-zero-shot-prompts-v1"
      clicked311={false}
      caseKey={2}
    />,
  );

  await act(async () => {
    fireEvent.click(screen.getByRole("button", { name: "Yes" }));
  });

  expect(writeText).toHaveBeenCalledTimes(1);
  expect(String(writeText.mock.calls[0][0])).toContain("| graffiti | yes | graffiti | no |");
  expect(screen.getByRole("status").textContent).toContain("Saved demo mode");
});
