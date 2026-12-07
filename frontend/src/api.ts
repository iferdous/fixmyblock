import type {
  ClassifyResponse,
  HealthResponse,
  NearbyResponse,
  PilotFeedbackRequest,
  PilotFeedbackResponse,
  WaitTimeResponse,
} from "./types";

const DEFAULT_API_BASE_URL = "http://127.0.0.1:8000";

export class ApiClientError extends Error {
  readonly status: number;
  readonly code: string;
  readonly userMessage: string;

  constructor(status: number, code: string, userMessage: string) {
    super(userMessage);
    this.name = "ApiClientError";
    this.status = status;
    this.code = code;
    this.userMessage = userMessage;
  }
}

export function resolveApiBaseUrl(override?: string): string {
  const configured = override ?? import.meta.env?.VITE_API_BASE_URL ?? DEFAULT_API_BASE_URL;
  return configured.replace(/\/+$/, "");
}

async function parseJsonResponse<T>(response: Response, fallbackMessage: string): Promise<T> {
  if (response.ok) {
    return (await response.json()) as T;
  }
  let code = `HTTP_${response.status}`;
  let detail = fallbackMessage;
  try {
    const body = (await response.json()) as { code?: string; detail?: string };
    if (body.code) {
      code = body.code;
    }
    if (body.detail && response.status < 500) {
      detail = body.detail;
    }
  } catch {
    // Keep the plain-English fallback message when the error body is not JSON.
  }
  throw new ApiClientError(response.status, code, detail);
}

export async function fetchHealth(
  baseUrl?: string,
  signal?: AbortSignal,
): Promise<HealthResponse> {
  const response = await fetch(`${resolveApiBaseUrl(baseUrl)}/health`, {
    method: "GET",
    cache: "no-store",
    signal,
  });
  return parseJsonResponse<HealthResponse>(response, "Could not reach the live API.");
}

export async function classifyPhoto(
  photo: Blob,
  filename: string,
  location?: { lat: number; lon: number } | null,
  baseUrl?: string,
  signal?: AbortSignal,
): Promise<ClassifyResponse> {
  const form = new FormData();
  form.append("photo", photo, filename);
  if (location) {
    form.append("lat", String(location.lat));
    form.append("lon", String(location.lon));
  }
  try {
    const response = await fetch(`${resolveApiBaseUrl(baseUrl)}/classify`, {
      method: "POST",
      body: form,
      signal,
    });
    return await parseJsonResponse<ClassifyResponse>(
      response,
      "We couldn't read that photo. Try a JPEG or PNG under 10 MB.",
    );
  } catch (error) {
    if (error instanceof ApiClientError) {
      throw error;
    }
    throw new ApiClientError(
      0,
      "NETWORK_ERROR",
      "We couldn't read that photo because the live API is unavailable. Try again or pick a saved demo photo.",
    );
  }
}

export async function classifyText(
  description: string,
  location?: { lat?: number; lon?: number } | null,
  baseUrl?: string,
  signal?: AbortSignal,
): Promise<ClassifyResponse> {
  const payload: { description: string; lat?: number; lon?: number } = {
    description: description.trim(),
  };
  if (
    location &&
    Number.isFinite(location.lat) &&
    Number.isFinite(location.lon)
  ) {
    payload.lat = location.lat;
    payload.lon = location.lon;
  }
  try {
    const response = await fetch(`${resolveApiBaseUrl(baseUrl)}/classify/text`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
      signal,
    });
    return await parseJsonResponse<ClassifyResponse>(
      response,
      "We couldn't match that description right now. Please try again.",
    );
  } catch (error) {
    if (error instanceof ApiClientError) {
      throw error;
    }
    throw new ApiClientError(
      0,
      "NETWORK_ERROR",
      "Text matching requires the live API, which is currently unavailable. Connect the local API or switch back to the saved demo photos.",
    );
  }
}

export async function fetchNearby(
  category: string,
  lat: number | null | undefined,
  lon: number | null | undefined,
  baseUrl?: string,
  signal?: AbortSignal,
): Promise<NearbyResponse> {
  const params = new URLSearchParams({ category });
  if (lat !== null && lat !== undefined && lon !== null && lon !== undefined) {
    params.set("lat", String(lat));
    params.set("lon", String(lon));
  }
  try {
    const response = await fetch(`${resolveApiBaseUrl(baseUrl)}/nearby?${params.toString()}`, {
      method: "GET",
      cache: "no-store",
      signal,
    });
    return await parseJsonResponse<NearbyResponse>(
      response,
      "Nearby reports are unavailable right now — try again.",
    );
  } catch (error) {
    if (error instanceof ApiClientError) {
      throw error;
    }
    throw new ApiClientError(
      0,
      "NETWORK_ERROR",
      "Nearby reports are unavailable right now — try again.",
    );
  }
}

export async function fetchHistory(
  category: string,
  zipCode: string,
  baseUrl?: string,
  signal?: AbortSignal,
): Promise<WaitTimeResponse> {
  const params = new URLSearchParams({ category, zip_code: zipCode });
  try {
    const response = await fetch(`${resolveApiBaseUrl(baseUrl)}/history?${params.toString()}`, {
      method: "GET",
      signal,
    });
    return await parseJsonResponse<WaitTimeResponse>(
      response,
      "Wait time unavailable right now — try again.",
    );
  } catch (error) {
    if (error instanceof ApiClientError) {
      throw error;
    }
    throw new ApiClientError(
      0,
      "NETWORK_ERROR",
      "Wait time unavailable right now — try again.",
    );
  }
}

export async function submitPilotFeedback(
  payload: PilotFeedbackRequest,
  baseUrl?: string,
  signal?: AbortSignal,
): Promise<PilotFeedbackResponse> {
  try {
    const response = await fetch(`${resolveApiBaseUrl(baseUrl)}/pilot/feedback`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
      signal,
    });
    return await parseJsonResponse<PilotFeedbackResponse>(
      response,
      "We couldn't save that pilot check-in right now.",
    );
  } catch (error) {
    if (error instanceof ApiClientError) {
      throw error;
    }
    throw new ApiClientError(
      0,
      "NETWORK_ERROR",
      "Pilot feedback requires the live API — copy the log row instead.",
    );
  }
}
