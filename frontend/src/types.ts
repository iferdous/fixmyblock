export type CategoryId =
  | "pothole"
  | "abandoned_vehicle"
  | "graffiti"
  | "illegal_dumping"
  | "streetlight"
  | "sidewalk";

export interface HealthResponse {
  status: "ok" | "degraded";
  model: string;
  model_version: string;
  db: "ok" | "unavailable";
  model_ready: boolean;
}

export interface Prediction {
  category: string;
  service_name: string;
  portal_category?: string;
  agency: string;
  match_score: number;
  rank: number;
}

export interface ClassifyResponse {
  predictions: Prediction[];
  top_category: string;
  service_name: string;
  portal_category?: string;
  agency: string;
  what_happens_next: string;
  report_url?: string;
  model_version: string;
  eval_note: string;
  eval_n: number | null;
  photo_id: string | null;
  requires_confirmation: true;
  match_mode?: "photo" | "text";
}

export interface NearbyReport {
  service_request_id: string;
  service_name: string;
  service_type: string;
  status: string;
  requested_datetime: string;
  closed_datetime: string | null;
  address: string | null;
  zip_code: string | null;
  approx_lat: number;
  approx_lon: number;
  distance_m: number;
  days_ago: number;
}

export interface NearbyResponse {
  available: boolean;
  reason: "no_location" | "outside_data_coverage" | null;
  same_category: NearbyReport[];
  related_category: NearbyReport[];
  total_count: number;
  same_category_count: number;
  related_category_count: number;
  radius_m: number;
  days: number;
  as_of: string | null;
  ingested_at: string | null;
  window_start: string | null;
  window_end: string | null;
  coverage_complete: boolean | null;
}

export interface WaitTimeResponse {
  window_days: number;
  as_of: string;
  ingested_at: string;
  window_start: string;
  window_end: string;
  coverage_complete: boolean;
  category: string;
  service_name: string;
  zip_code: string | null;
  median_days: number | null;
  n: number;
  status: "ok" | "not_enough_data";
  citywide_median_days: number | null;
  citywide_n: number;
}

export interface RouteMeta {
  category: string;
  label: string;
  portal_category: string;
  service_name: string;
  agency: string;
  what_happens_next: string;
  official_url: string;
}

export interface DemoCase {
  id: string;
  photo: string;
  photo_id: string;
  category: CategoryId;
  zip_code: string;
  lat: number;
  lon: number;
  block_label: string;
  caption: string;
  source_collection: string;
  source_page: string;
  source_author: string;
  licence_id: string;
  licence_url: string;
  privacy_note: string;
  classify: ClassifyResponse;
  history: WaitTimeResponse;
  nearby: NearbyResponse;
  history_by_category: Partial<Record<string, WaitTimeResponse>>;
  nearby_by_category: Partial<Record<string, NearbyResponse>>;
}

export interface DemoDataset {
  _notice: string;
  generated_at: string;
  as_of: string;
  ingested_at: string;
  routes: Record<string, RouteMeta>;
  cases: DemoCase[];
}

export interface LocationContext {
  lat: number;
  lon: number;
  zipCode: string;
  label: string;
  source: "demo" | "browser" | "skipped";
}

export type ApiMode = "checking" | "live" | "demo";

export type PilotVerdict = "yes" | "no" | "not_sure";

export interface PilotFeedbackRequest {
  participant_id?: string | null;
  source_mode: "demo" | "upload" | "text";
  top_category: string;
  selected_category: string;
  verdict: PilotVerdict;
  clicked_311?: boolean;
  note?: string | null;
}

export interface PilotFeedbackResponse {
  recorded: true;
  feedback_id: string;
  persisted: boolean;
  top3_saved: boolean;
}
