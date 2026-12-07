import demoRaw from "./demo-data.json";
import type { DemoDataset, RouteMeta } from "./types";

const demoDataset = demoRaw as unknown as DemoDataset;

export const MAX_UPLOAD_BYTES = 10 * 1024 * 1024;
export const ALLOWED_IMAGE_TYPES = new Set(["image/jpeg", "image/png"]);
export const PHILLY_CITY_HALL = { lat: 39.9526, lon: -75.1652 } as const;
export const OFFICIAL_311_HOME_URL = "https://www.phila.gov/services/philly311/";
export const DEFAULT_OFFICIAL_311_FORM_URL = "https://iframe.publicstuff.com/#?client_id=242";

export function resolveOfficialFormUrl(override?: string): string {
  return override || import.meta.env?.VITE_OFFICIAL_311_FORM_URL || DEFAULT_OFFICIAL_311_FORM_URL;
}

export const PORTAL_CATEGORY_NAMES: Record<string, string> = {
  pothole: "Pothole Repair",
  abandoned_vehicle: "Abandoned Automobile",
  graffiti: "Graffiti Removal Request",
  illegal_dumping: "Illegal Dumping",
  streetlight: "Street Light Out",
  sidewalk: "Dangerous Sidewalk",
  missed_trash: "Rubbish Collection",
  vacant_lot: "Vacant Lot Clean Up",
};

export const CATEGORY_LABELS: Record<string, string> = {
  pothole: "Pothole Repair",
  abandoned_vehicle: "Abandoned Vehicle",
  graffiti: "Graffiti Removal",
  illegal_dumping: "Illegal Dumping",
  streetlight: "Street Light Outage",
  sidewalk: "Dangerous Sidewalk",
  missed_trash: "Rubbish Collection",
  vacant_lot: "Vacant Lot",
};

export const ROUTE_CATALOG: Record<string, RouteMeta> = demoDataset.routes;

export function getRouteMeta(category: string): RouteMeta {
  return (
    ROUTE_CATALOG[category] ?? {
      category,
      label: CATEGORY_LABELS[category] ?? category,
      portal_category: PORTAL_CATEGORY_NAMES[category] ?? CATEGORY_LABELS[category] ?? category,
      service_name: CATEGORY_LABELS[category] ?? category,
      agency: "City of Philadelphia",
      what_happens_next: "The city will review your report and assign it to the right department.",
      official_url: OFFICIAL_311_HOME_URL,
    }
  );
}

export function formatCategoryLabel(category: string): string {
  return ROUTE_CATALOG[category]?.label ?? CATEGORY_LABELS[category] ?? category;
}

/**
 * Present uncalibrated cosine-softmax rankings as relative match scores
 * (for example "0.72"), never as calibrated percentages.
 */
export function formatMatchScore(score: number): string {
  if (!Number.isFinite(score)) {
    return "0.00";
  }
  return Math.max(0, Math.min(1, score)).toFixed(2);
}

export function formatMedianDays(days: number | null): string {
  if (days === null || !Number.isFinite(days)) {
    return "—";
  }
  if (days >= 100) {
    return `${Math.round(days)} days`;
  }
  return `${days.toFixed(1)} days`;
}

export function formatDistance(distanceM: number): string {
  return `${Math.round(distanceM)} m away`;
}

export function formatReportedAgo(daysAgo: number): string {
  if (daysAgo <= 0) {
    return "reported today";
  }
  if (daysAgo === 1) {
    return "reported 1 day ago";
  }
  return `reported ${daysAgo} days ago`;
}

export function formatShortDate(iso: string | null | undefined): string {
  if (!iso) {
    return "unknown";
  }
  const parsed = new Date(iso);
  if (Number.isNaN(parsed.getTime())) {
    return iso;
  }
  return parsed.toLocaleDateString("en-US", {
    year: "numeric",
    month: "short",
    day: "numeric",
    timeZone: "UTC",
  });
}

/**
 * Validate file type and 10 MB upload limit before making a network round trip.
 */
export function validatePhotoFile(file: Pick<File, "type" | "size" | "name">): string | null {
  if (file.size > MAX_UPLOAD_BYTES) {
    return "Photo must be under 10 MB.";
  }
  const lower = file.name.toLowerCase();
  const hasAllowedExt = lower.endsWith(".jpg") || lower.endsWith(".jpeg") || lower.endsWith(".png");
  if (file.type && !ALLOWED_IMAGE_TYPES.has(file.type)) {
    return "We couldn't read that photo. Try a JPEG or PNG under 10 MB.";
  }
  if (!file.type && !hasAllowedExt) {
    return "We couldn't read that photo. Try a JPEG or PNG under 10 MB.";
  }
  return null;
}
