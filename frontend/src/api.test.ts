import { afterEach, expect, test, vi } from "vitest";

import {
  ApiClientError,
  classifyPhoto,
  fetchHealth,
  fetchHistory,
  fetchNearby,
  submitPilotFeedback,
} from "./api";

afterEach(() => {
  vi.restoreAllMocks();
});

test("classifyPhoto sends FormData with optional coordinates and strips trailing slash", async () => {
  const fetchMock = vi.fn().mockResolvedValue(
    new Response(
      JSON.stringify({
        predictions: [],
        top_category: "pothole",
        service_name: "Street Defect",
        agency: "Department of Streets",
        what_happens_next: "Streets reviews it.",
        model_version: "clip-ViT-B-32-zero-shot-prompts-v1",
        eval_note: "Top-1 90.0%",
        eval_n: 30,
        photo_id: "id-1",
        requires_confirmation: true,
      }),
      { status: 200 },
    ),
  );
  vi.stubGlobal("fetch", fetchMock);

  const blob = new Blob([new Uint8Array([1, 2, 3])], { type: "image/jpeg" });
  const res = await classifyPhoto(blob, "hole.jpg", { lat: 39.94, lon: -75.21 }, "http://127.0.0.1:8000/");

  expect(res.top_category).toBe("pothole");
  const [url, init] = fetchMock.mock.calls[0] as [string, RequestInit];
  expect(url).toBe("http://127.0.0.1:8000/classify");
  expect(init.method).toBe("POST");
  expect(init.body).toBeInstanceOf(FormData);
});

test("HTTP 5xx errors fall back to plain-English messages instead of exposing server internals", async () => {
  vi.stubGlobal(
    "fetch",
    vi.fn().mockResolvedValue(
      new Response(JSON.stringify({ code: "INTERNAL_ERROR", detail: "Traceback psycopg" }), {
        status: 500,
      }),
    ),
  );

  await expect(fetchHistory("pothole", "19143", "http://127.0.0.1:8000")).rejects.toThrowError(
    "Wait time unavailable right now — try again.",
  );
});

test("HTTP 4xx errors preserve safe API validation messages", async () => {
  vi.stubGlobal(
    "fetch",
    vi.fn().mockResolvedValue(
      new Response(JSON.stringify({ code: "INVALID_IMAGE", detail: "Use a JPEG or PNG photo." }), {
        status: 415,
      }),
    ),
  );

  try {
    await classifyPhoto(new Blob(["bad"]), "bad.txt", null, "http://127.0.0.1:8000");
    expect.unreachable("Expected classifyPhoto to throw");
  } catch (err) {
    expect(err).toBeInstanceOf(ApiClientError);
    expect((err as ApiClientError).userMessage).toBe("Use a JPEG or PNG photo.");
  }
});

test("fetchNearby omits coordinates when null and fetchHealth disables cache", async () => {
  const fetchMock = vi.fn<typeof fetch>(() =>
    Promise.resolve(new Response(JSON.stringify({ available: false }), { status: 200 })),
  );
  vi.stubGlobal("fetch", fetchMock);

  await fetchNearby("pothole", null, null, "http://127.0.0.1:8000");
  expect(fetchMock.mock.calls[0][0]).toBe("http://127.0.0.1:8000/nearby?category=pothole");

  await fetchHealth("http://127.0.0.1:8000");
  expect(fetchMock.mock.calls[1][1]).toMatchObject({ cache: "no-store" });
});

test("submitPilotFeedback posts JSON to /pilot/feedback", async () => {
  const fetchMock = vi.fn().mockResolvedValue(
    new Response(
      JSON.stringify({
        recorded: true,
        feedback_id: "fb-1",
        persisted: true,
        top3_saved: true,
      }),
      { status: 200 },
    ),
  );
  vi.stubGlobal("fetch", fetchMock);

  const res = await submitPilotFeedback(
    {
      participant_id: "P05",
      source_mode: "upload",
      top_category: "pothole",
      selected_category: "sidewalk",
      verdict: "no",
      clicked_311: true,
      note: "curb sinking",
    },
    "http://127.0.0.1:8000/",
  );

  expect(res.top3_saved).toBe(true);
  const [url, init] = fetchMock.mock.calls[0] as [string, RequestInit];
  expect(url).toBe("http://127.0.0.1:8000/pilot/feedback");
  expect(init.method).toBe("POST");
  expect(JSON.parse(String(init.body))).toMatchObject({
    participant_id: "P05",
    verdict: "no",
    clicked_311: true,
  });
});
