import { Suspense, lazy, useCallback, useEffect, useRef, useState } from "react";

import {
  ApiClientError,
  classifyPhoto,
  classifyText,
  fetchHealth,
  fetchHistory,
  fetchNearby,
} from "./api";
import { DuplicatesCard } from "./components/DuplicatesCard";
import { Footer } from "./components/Footer";
import { Header } from "./components/Header";
import { PhotoInput } from "./components/PhotoInput";
import { PilotFeedbackBar } from "./components/PilotFeedbackBar";
import { RoutingCard } from "./components/RoutingCard";
import { TextFallback } from "./components/TextFallback";
import { TopThreeCard } from "./components/TopThreeCard";
import { WaitTimeCard } from "./components/WaitTimeCard";
import {
  DEMO_CASES,
  fetchDemoPhotoBlob,
  findDemoCase,
  getSavedHistory,
  getSavedNearby,
} from "./demo";
import { formatCategoryLabel, validatePhotoFile } from "./routes";

const LazyNearbyMap = lazy(() =>
  import("./map").then((module) => ({ default: module.NearbyMap })),
);
import type {
  ApiMode,
  ClassifyResponse,
  DemoCase,
  LocationContext,
  NearbyResponse,
  WaitTimeResponse,
} from "./types";

export interface AppProps {
  apiBaseUrl?: string;
  initialMode?: ApiMode;
  initialDemoId?: string;
}

function demoLocation(demoCase: DemoCase): LocationContext {
  return {
    lat: demoCase.lat,
    lon: demoCase.lon,
    zipCode: demoCase.zip_code,
    label: demoCase.block_label,
    source: "demo",
  };
}

export function App({ apiBaseUrl, initialMode = "checking", initialDemoId }: AppProps = {}) {
  const startingDemo = (initialDemoId ? findDemoCase(initialDemoId) : undefined) ?? DEMO_CASES[0];

  const [apiMode, setApiMode] = useState<ApiMode>(initialMode);
  const [activeDemoId, setActiveDemoId] = useState<string | null>(startingDemo.id);
  const [previewUrl, setPreviewUrl] = useState<string>(startingDemo.photo);
  const [previewLabel, setPreviewLabel] = useState<string>(
    formatCategoryLabel(startingDemo.category),
  );
  const [previewCaption, setPreviewCaption] = useState<string>(startingDemo.caption);
  const [sourceAttribution, setSourceAttribution] = useState<string | undefined>(
    `${startingDemo.source_collection} · ${startingDemo.source_author} (${startingDemo.licence_id})`,
  );

  const [location, setLocation] = useState<LocationContext | null>(() =>
    demoLocation(startingDemo),
  );
  const [showLocationPrompt, setShowLocationPrompt] = useState(false);

  const [classify, setClassify] = useState<ClassifyResponse | null>(startingDemo.classify);
  const [selectedCategory, setSelectedCategory] = useState<string>(
    startingDemo.classify.top_category,
  );
  const [history, setHistory] = useState<WaitTimeResponse | null>(startingDemo.history);
  const [nearby, setNearby] = useState<NearbyResponse | null>(startingDemo.nearby);

  const [isClassifying, setIsClassifying] = useState(false);
  const [slowClassify, setSlowClassify] = useState(false);
  const [uploadError, setUploadError] = useState<string | null>(null);

  const [isLoadingHistory, setIsLoadingHistory] = useState(false);
  const [historyError, setHistoryError] = useState<string | null>(null);
  const [isLoadingNearby, setIsLoadingNearby] = useState(false);
  const [nearbyError, setNearbyError] = useState<string | null>(null);

  const [inputMode, setInputMode] = useState<"photo" | "text">("photo");
  const [textDescription, setTextDescription] = useState("");
  const [isTextMatching, setIsTextMatching] = useState(false);
  const [textError, setTextError] = useState<string | null>(null);
  const [clicked311, setClicked311] = useState(false);
  const [pilotCaseKey, setPilotCaseKey] = useState(0);

  const objectUrlRef = useRef<string | null>(null);
  const lastUploadedFileRef = useRef<File | null>(null);
  const requestSeqRef = useRef(0);

  useEffect(() => {
    return () => {
      if (objectUrlRef.current) {
        URL.revokeObjectURL(objectUrlRef.current);
      }
    };
  }, []);

  useEffect(() => {
    if (initialMode !== "checking") {
      return;
    }
    const controller = new AbortController();
    fetchHealth(apiBaseUrl, controller.signal)
      .then(() => {
        setApiMode("live");
      })
      .catch((error: unknown) => {
        if (error instanceof DOMException && error.name === "AbortError") {
          return;
        }
        setApiMode("demo");
      });
    return () => controller.abort();
  }, [apiBaseUrl, initialMode]);

  const loadHistoryFor = useCallback(
    async (category: string, zipCode: string, demoFallback: DemoCase | undefined) => {
      setIsLoadingHistory(true);
      setHistoryError(null);
      try {
        const result = await fetchHistory(category, zipCode, apiBaseUrl);
        setHistory(result);
      } catch (error) {
        if (demoFallback && apiMode !== "live") {
          setHistory(getSavedHistory(demoFallback, category));
        } else {
          setHistory(null);
          setHistoryError(
            error instanceof ApiClientError
              ? error.userMessage
              : "Wait time unavailable right now — try again.",
          );
        }
      } finally {
        setIsLoadingHistory(false);
      }
    },
    [apiBaseUrl, apiMode],
  );

  const loadNearbyFor = useCallback(
    async (
      category: string,
      loc: LocationContext | null,
      demoFallback: DemoCase | undefined,
    ) => {
      if (!loc || loc.source === "skipped" || !Number.isFinite(loc.lat) || !Number.isFinite(loc.lon)) {
        setNearby(null);
        setNearbyError(null);
        setIsLoadingNearby(false);
        return;
      }
      setIsLoadingNearby(true);
      setNearbyError(null);
      try {
        const result = await fetchNearby(category, loc.lat, loc.lon, apiBaseUrl);
        setNearby(result);
      } catch (error) {
        if (demoFallback && apiMode !== "live") {
          setNearby(getSavedNearby(demoFallback, category));
        } else {
          setNearby(null);
          setNearbyError(
            error instanceof ApiClientError
              ? error.userMessage
              : "Nearby reports are unavailable right now — try again.",
          );
        }
      } finally {
        setIsLoadingNearby(false);
      }
    },
    [apiBaseUrl, apiMode],
  );

  const runLiveClassification = useCallback(
    async (blob: Blob, filename: string, loc: LocationContext | null) => {
      const seq = ++requestSeqRef.current;
      setIsClassifying(true);
      setSlowClassify(false);
      setUploadError(null);

      const slowTimer = window.setTimeout(() => {
        if (requestSeqRef.current === seq) {
          setSlowClassify(true);
        }
      }, 5000);

      try {
        const coords = loc && Number.isFinite(loc.lat) && Number.isFinite(loc.lon)
          ? { lat: loc.lat, lon: loc.lon }
          : null;
        const result = await classifyPhoto(blob, filename, coords, apiBaseUrl);
        if (requestSeqRef.current !== seq) {
          return;
        }
        setClassify(result);
        setSelectedCategory(result.top_category);
        setClicked311(false);
        setPilotCaseKey((prev) => prev + 1);
        setApiMode("live");

        const targetZip = loc?.zipCode || "19143";
        await Promise.all([
          loadHistoryFor(result.top_category, targetZip, undefined),
          loadNearbyFor(result.top_category, loc, undefined),
        ]);
      } catch (error) {
        if (requestSeqRef.current !== seq) {
          return;
        }
        setUploadError(
          error instanceof ApiClientError
            ? error.userMessage
            : "We couldn't read that photo. Try a JPEG or PNG under 10 MB.",
        );
      } finally {
        window.clearTimeout(slowTimer);
        if (requestSeqRef.current === seq) {
          setIsClassifying(false);
          setSlowClassify(false);
        }
      }
    },
    [apiBaseUrl, loadHistoryFor, loadNearbyFor],
  );

  async function handleSelectDemo(demoCase: DemoCase) {
    if (objectUrlRef.current) {
      URL.revokeObjectURL(objectUrlRef.current);
      objectUrlRef.current = null;
    }
    lastUploadedFileRef.current = null;
    const nextLocation = demoLocation(demoCase);

    setActiveDemoId(demoCase.id);
    setPreviewUrl(demoCase.photo);
    setPreviewLabel(formatCategoryLabel(demoCase.category));
    setPreviewCaption(demoCase.caption);
    setSourceAttribution(
      `${demoCase.source_collection} · ${demoCase.source_author} (${demoCase.licence_id})`,
    );
    setLocation(nextLocation);
    setShowLocationPrompt(false);
    setUploadError(null);
    setHistoryError(null);
    setNearbyError(null);

    if (apiMode === "live") {
      try {
        const blob = await fetchDemoPhotoBlob(demoCase.photo);
        await runLiveClassification(blob, `${demoCase.id}.jpg`, nextLocation);
        return;
      } catch {
        // Fall back cleanly to the saved demo snapshot if fetching fails.
      }
    }

    setClassify(demoCase.classify);
    setSelectedCategory(demoCase.classify.top_category);
    setClicked311(false);
    setPilotCaseKey((prev) => prev + 1);
    setHistory(demoCase.history);
    setNearby(demoCase.nearby);
  }

  async function handleSelectFile(file: File) {
    const validationError = validatePhotoFile(file);
    if (validationError) {
      setUploadError(validationError);
      return;
    }

    if (objectUrlRef.current) {
      URL.revokeObjectURL(objectUrlRef.current);
    }
    const nextUrl = URL.createObjectURL(file);
    objectUrlRef.current = nextUrl;
    lastUploadedFileRef.current = file;

    setActiveDemoId(null);
    setPreviewUrl(nextUrl);
    setPreviewLabel(file.name);
    setPreviewCaption("Uploaded photo (EXIF metadata is stripped before analysis).");
    setSourceAttribution(undefined);
    setShowLocationPrompt(true);
    setLocation(null);
    setHistory(null);
    setNearby(null);
    setHistoryError(null);
    setNearbyError(null);

    await runLiveClassification(file, file.name, null);
  }

  async function handleRetryClassify() {
    if (lastUploadedFileRef.current) {
      await runLiveClassification(
        lastUploadedFileRef.current,
        lastUploadedFileRef.current.name,
        location,
      );
      return;
    }
    if (activeDemoId) {
      const demo = findDemoCase(activeDemoId);
      if (demo) {
        await handleSelectDemo(demo);
      }
    }
  }

  async function handleSelectCategory(category: string) {
    setSelectedCategory(category);
    const activeDemo = activeDemoId ? findDemoCase(activeDemoId) : undefined;

    if (apiMode !== "live" && activeDemo) {
      setHistory(getSavedHistory(activeDemo, category));
      setNearby(location ? getSavedNearby(activeDemo, category) : null);
      setHistoryError(null);
      setNearbyError(null);
      return;
    }

    const zipCode = location?.zipCode || "19143";
    await Promise.all([
      loadHistoryFor(category, zipCode, activeDemo),
      loadNearbyFor(category, location, activeDemo),
    ]);
  }

  function handleShareGeolocation() {
    if (typeof navigator === "undefined" || !navigator.geolocation) {
      setShowLocationPrompt(false);
      setLocation(null);
      return;
    }
    navigator.geolocation.getCurrentPosition(
      (pos) => {
        const nextLoc: LocationContext = {
          lat: Number(pos.coords.latitude.toFixed(4)),
          lon: Number(pos.coords.longitude.toFixed(4)),
          zipCode: location?.zipCode ?? "",
          label: `${pos.coords.latitude.toFixed(4)}, ${pos.coords.longitude.toFixed(4)}`,
          source: "browser",
        };
        setLocation(nextLoc);
        setShowLocationPrompt(false);
        if (apiMode === "live" && classify) {
          void loadNearbyFor(selectedCategory, nextLoc, undefined);
          if (!history) {
            void loadHistoryFor(selectedCategory, nextLoc.zipCode || "19143", undefined);
          }
        }
      },
      () => {
        setLocation(null);
        setShowLocationPrompt(false);
        setNearby(null);
      },
      { timeout: 8000 },
    );
  }

  function handleSubmitZip(zipCode: string) {
    const nextLoc: LocationContext = {
      lat: Number.NaN,
      lon: Number.NaN,
      zipCode,
      label: `ZIP ${zipCode} (no street coordinates)`,
      source: "browser",
    };
    setLocation(nextLoc);
    setShowLocationPrompt(false);
    setNearby(null);
    if (classify) {
      void loadHistoryFor(
        selectedCategory,
        zipCode,
        activeDemoId ? findDemoCase(activeDemoId) : undefined,
      );
    }
  }

  function handleSkipLocation() {
    setLocation(null);
    setShowLocationPrompt(false);
    setNearby(null);
    setNearbyError(null);
    if (apiMode === "live" || !activeDemoId) {
      void loadHistoryFor(
        selectedCategory,
        "19143",
        activeDemoId ? findDemoCase(activeDemoId) : undefined,
      );
    }
  }

  function handleSwitchToText() {
    setInputMode("text");
    setActiveDemoId(null);
    setClassify(null);
    setHistory(null);
    setNearby(null);
    setLocation(null);
    setHistoryError(null);
    setNearbyError(null);
    setTextError(null);
  }

  function handleSwitchToPhoto() {
    setInputMode("photo");
    setTextError(null);
    void handleSelectDemo(DEMO_CASES[0]);
  }

  function handlePickMapLocation(coords: { lat: number; lon: number }) {
    const nextLoc: LocationContext = {
      lat: coords.lat,
      lon: coords.lon,
      zipCode: location?.zipCode ?? "",
      label: `${coords.lat.toFixed(4)}, ${coords.lon.toFixed(4)}`,
      source: "browser",
    };
    setLocation(nextLoc);
    if (classify && apiMode === "live") {
      void loadNearbyFor(selectedCategory, nextLoc, undefined);
    }
  }

  async function handleSubmitText() {
    if (!location) {
      return;
    }
    const seq = ++requestSeqRef.current;
    setIsTextMatching(true);
    setTextError(null);
    try {
      const coords =
        Number.isFinite(location.lat) && Number.isFinite(location.lon)
          ? { lat: location.lat, lon: location.lon }
          : null;
      const result = await classifyText(textDescription, coords, apiBaseUrl);
      if (requestSeqRef.current !== seq) {
        return;
      }
      setClassify(result);
      setSelectedCategory(result.top_category);
      setClicked311(false);
      setPilotCaseKey((prev) => prev + 1);
      setApiMode("live");

      const targetZip = location.zipCode || "19143";
      await Promise.all([
        loadHistoryFor(result.top_category, targetZip, undefined),
        loadNearbyFor(result.top_category, location, undefined),
      ]);
    } catch (error) {
      if (requestSeqRef.current !== seq) {
        return;
      }
      setTextError(
        error instanceof ApiClientError
          ? error.userMessage
          : "We couldn't match that description right now. Please try again.",
      );
    } finally {
      if (requestSeqRef.current === seq) {
        setIsTextMatching(false);
      }
    }
  }

  const hasZipLocation = Boolean(location?.zipCode);
  const hasCoordinates = Boolean(
    location && Number.isFinite(location.lat) && Number.isFinite(location.lon),
  );
  const activeDemo = activeDemoId ? findDemoCase(activeDemoId) : undefined;

  return (
    <>
      <Header apiMode={apiMode} />

      {apiMode === "demo" ? (
        <div className="mode-banner" role="note">
          <div className="mode-banner-inner">
            <span>Showing saved demo cases — live API not connected.</span>
            <span>Pre-computed results come from the verified Stage 7 snapshot.</span>
          </div>
        </div>
      ) : null}

      <main className="workspace">
        <div className="answer-column">
          {inputMode === "photo" ? (
            <PhotoInput
              demoCases={DEMO_CASES}
              activeDemoId={activeDemoId}
              previewUrl={previewUrl}
              previewLabel={previewLabel}
              previewCaption={previewCaption}
              sourceAttribution={sourceAttribution}
              location={location}
              showLocationPrompt={showLocationPrompt}
              isClassifying={isClassifying}
              slowClassify={slowClassify}
              uploadError={uploadError}
              onSelectDemo={(item) => void handleSelectDemo(item)}
              onSelectFile={(file) => void handleSelectFile(file)}
              onRetryClassify={() => void handleRetryClassify()}
              onShareGeolocation={handleShareGeolocation}
              onSubmitZip={handleSubmitZip}
              onSkipLocation={handleSkipLocation}
              onSwitchToText={handleSwitchToText}
            />
          ) : (
            <TextFallback
              description={textDescription}
              location={location}
              isMatching={isTextMatching}
              apiOffline={apiMode === "demo"}
              error={textError}
              onChangeDescription={setTextDescription}
              onSubmitText={() => void handleSubmitText()}
              onShareGeolocation={handleShareGeolocation}
              onSubmitZip={handleSubmitZip}
              onSwitchToPhoto={handleSwitchToPhoto}
            />
          )}

          {classify ? (
            <>
              <TopThreeCard
                classify={classify}
                selectedCategory={selectedCategory}
                onSelectCategory={(cat) => void handleSelectCategory(cat)}
              />

              <RoutingCard
                selectedCategory={selectedCategory}
                reportUrl={classify.report_url}
                onClickReport={() => setClicked311(true)}
              />

              <WaitTimeCard
                history={history}
                hasZipLocation={hasZipLocation}
                isLoading={isLoadingHistory}
                error={historyError}
                onRetry={() =>
                  void loadHistoryFor(selectedCategory, location?.zipCode || "19143", activeDemo)
                }
              />

              <DuplicatesCard
                nearby={nearby}
                hasCoordinates={hasCoordinates}
                isLoading={isLoadingNearby}
                error={nearbyError}
                onRetry={() => void loadNearbyFor(selectedCategory, location, activeDemo)}
              />

              <PilotFeedbackBar
                apiMode={apiMode}
                apiBaseUrl={apiBaseUrl}
                sourceMode={
                  inputMode === "text" ? "text" : activeDemoId !== null ? "demo" : "upload"
                }
                topCategory={classify.top_category}
                selectedCategory={selectedCategory}
                modelVersion={classify.model_version}
                clicked311={clicked311}
                caseKey={pilotCaseKey}
              />
            </>
          ) : null}
        </div>

        <aside className="map-column" aria-label="Philadelphia nearby reports map">
          <Suspense
            fallback={
              <section className="card" aria-label="Loading map">
                <p className="card-kicker">Nearby context map</p>
                <div className="map-shell map-fallback-box">Loading interactive map…</div>
              </section>
            }
          >
            <LazyNearbyMap
              location={hasCoordinates ? location : null}
              nearby={nearby}
              onPickLocation={inputMode === "text" ? handlePickMapLocation : undefined}
            />
          </Suspense>
        </aside>
      </main>

      <Footer demoCases={DEMO_CASES} />
    </>
  );
}
