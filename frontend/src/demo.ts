import demoRaw from "./demo-data.json";
import type { DemoCase, DemoDataset, NearbyResponse, WaitTimeResponse } from "./types";

const demoDataset = demoRaw as unknown as DemoDataset;

function resolvePublicAsset(assetPath: string): string {
  const base = import.meta.env?.BASE_URL ?? "/";
  if (assetPath.startsWith("/") && base !== "/") {
    return `${base.replace(/\/+$/, "")}${assetPath}`;
  }
  return assetPath;
}

export const DEMO_NOTICE = demoDataset._notice;
export const DEMO_AS_OF = demoDataset.as_of;
export const DEMO_CASES: DemoCase[] = demoDataset.cases.map((item) => ({
  ...item,
  photo: resolvePublicAsset(item.photo),
}));

export function findDemoCase(id: string): DemoCase | undefined {
  return DEMO_CASES.find((item) => item.id === id);
}

export function getSavedHistory(demoCase: DemoCase, category: string): WaitTimeResponse {
  return demoCase.history_by_category[category] ?? demoCase.history;
}

export function getSavedNearby(demoCase: DemoCase, category: string): NearbyResponse {
  return demoCase.nearby_by_category[category] ?? demoCase.nearby;
}

export async function fetchDemoPhotoBlob(photoPath: string, signal?: AbortSignal): Promise<Blob> {
  const response = await fetch(photoPath, { signal });
  if (!response.ok) {
    throw new Error(`Could not load demo photo ${photoPath}.`);
  }
  return response.blob();
}
