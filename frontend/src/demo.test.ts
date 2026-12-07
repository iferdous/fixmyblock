import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";

import { expect, test } from "vitest";

import demoData from "./demo-data.json";
import { DEMO_CASES } from "./demo";
import { formatMatchScore, validatePhotoFile } from "./routes";

const SRC_DIR = path.dirname(fileURLToPath(import.meta.url));
const PUBLIC_DIR = path.resolve(SRC_DIR, "../public");
const V1_PHOTO_CATEGORIES = new Set([
  "pothole",
  "abandoned_vehicle",
  "graffiti",
  "illegal_dumping",
  "streetlight",
  "sidewalk",
]);

test("every demo case photo exists on disk and passes Stage 8 checklist", () => {
  expect(DEMO_CASES.length).toBeGreaterThanOrEqual(6);
  expect(DEMO_CASES.length).toBeLessThanOrEqual(8);
  expect(demoData._notice).toContain("block-level reported locations");

  const seenCategories = new Set<string>();
  for (const item of DEMO_CASES) {
    expect(V1_PHOTO_CATEGORIES.has(item.category)).toBe(true);
    seenCategories.add(item.category);

    const diskPath = path.join(PUBLIC_DIR, item.photo.replace(/^\/+/, ""));
    expect(fs.existsSync(diskPath)).toBe(true);
    expect(fs.statSync(diskPath).size).toBeGreaterThan(0);

    expect(item.zip_code).toMatch(/^[0-9]{5}$/);
    expect(item.lat).toBeGreaterThan(39.85);
    expect(item.lat).toBeLessThan(40.15);
    expect(item.lon).toBeGreaterThan(-75.3);
    expect(item.lon).toBeLessThan(-74.95);

    expect(item.classify.top_category).toBe(item.category);
    expect(item.classify.predictions).toHaveLength(3);
    expect(item.history.n).toBeGreaterThanOrEqual(10);
    expect(item.history.status).toBe("ok");
    expect(item.nearby.available).toBe(true);
    expect(item.nearby.total_count).toBeGreaterThanOrEqual(1);
  }

  expect(seenCategories).toEqual(V1_PHOTO_CATEGORIES);
});

test("maplibre-gl is isolated strictly inside frontend/src/map.tsx", () => {
  const files: string[] = [];
  function walk(dir: string) {
    for (const entry of fs.readdirSync(dir, { withFileTypes: true })) {
      const full = path.join(dir, entry.name);
      if (entry.isDirectory()) {
        walk(full);
      } else if (/\.(ts|tsx)$/.test(entry.name) && !/\.test\.(ts|tsx)$/.test(entry.name)) {
        files.push(full);
      }
    }
  }
  walk(SRC_DIR);

  const importers = files.filter((file) =>
    fs.readFileSync(file, "utf8").includes("maplibre-gl"),
  );
  expect(importers).toEqual([path.join(SRC_DIR, "map.tsx")]);
});

test("match score formatting uses decimal scores and upload validation enforces 10 MB", () => {
  expect(formatMatchScore(0.723)).toBe("0.72");
  expect(formatMatchScore(0.723)).not.toContain("%");

  expect(validatePhotoFile({ name: "large.jpg", size: 11 * 1024 * 1024, type: "image/jpeg" })).toBe(
    "Photo must be under 10 MB.",
  );
  expect(validatePhotoFile({ name: "ok.png", size: 1024, type: "image/png" })).toBeNull();
});
