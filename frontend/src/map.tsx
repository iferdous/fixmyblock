import {
  type GeoJSONSource,
  Map as MapLibreMap,
  Marker,
  NavigationControl,
  Popup,
} from "maplibre-gl";
import "maplibre-gl/dist/maplibre-gl.css";
import { useEffect, useMemo, useRef, useState } from "react";

import {
  PHILLY_CITY_HALL,
  formatDistance,
  formatReportedAgo,
  formatShortDate,
} from "./routes";
import type { LocationContext, NearbyReport, NearbyResponse } from "./types";

const OPENFREEMAP_STYLE_URL = "https://tiles.openfreemap.org/styles/positron";
const NEARBY_SOURCE_ID = "nearby-reports-source";
const NEARBY_LAYER_ID = "nearby-reports-layer";

interface NearbyMapProps {
  location: LocationContext | null;
  nearby: NearbyResponse | null;
  onPickLocation?: (coords: { lat: number; lon: number }) => void;
}

interface FeatureProps {
  service_name: string;
  service_type: string;
  status: string;
  requested_date: string;
  days_ago: number;
  distance_m: number;
  is_same: boolean;
  is_open: boolean;
}

interface GeoJsonPointFeature {
  type: "Feature";
  geometry: {
    type: "Point";
    coordinates: [number, number];
  };
  properties: FeatureProps;
}

function buildGeoJson(nearby: NearbyResponse | null) {
  const features: GeoJsonPointFeature[] = [];
  if (!nearby || !nearby.available) {
    return { type: "FeatureCollection" as const, features };
  }

  const pushReports = (reports: NearbyReport[], isSame: boolean) => {
    for (const report of reports) {
      features.push({
        type: "Feature",
        geometry: {
          type: "Point",
          coordinates: [report.approx_lon, report.approx_lat],
        },
        properties: {
          service_name: report.service_name,
          service_type: report.service_type || report.service_name,
          status: report.status,
          requested_date: formatShortDate(report.requested_datetime),
          days_ago: report.days_ago,
          distance_m: report.distance_m,
          is_same: isSame,
          is_open: report.status.toLowerCase() === "open",
        },
      });
    }
  };

  pushReports(nearby.same_category, true);
  pushReports(nearby.related_category, false);
  return { type: "FeatureCollection" as const, features };
}

function supportsWebGL(): boolean {
  if (typeof window === "undefined" || typeof document === "undefined") {
    return false;
  }
  try {
    const canvas = document.createElement("canvas");
    return Boolean(
      window.WebGL2RenderingContext &&
        (canvas.getContext("webgl2") || canvas.getContext("webgl")),
    );
  } catch {
    return false;
  }
}

export function NearbyMap({ location, nearby, onPickLocation }: NearbyMapProps) {
  const containerRef = useRef<HTMLDivElement | null>(null);
  const mapRef = useRef<MapLibreMap | null>(null);
  const photoMarkerRef = useRef<Marker | null>(null);
  const popupRef = useRef<Popup | null>(null);
  const onPickRef = useRef(onPickLocation);
  onPickRef.current = onPickLocation;
  const [mapReady, setMapReady] = useState(false);
  const [webglUnavailable, setWebglUnavailable] = useState(false);

  const center = useMemo(
    () =>
      location
        ? { lat: location.lat, lon: location.lon, zoom: 15.3 }
        : { lat: PHILLY_CITY_HALL.lat, lon: PHILLY_CITY_HALL.lon, zoom: 12.2 },
    [location],
  );

  const geoJson = useMemo(() => buildGeoJson(nearby), [nearby]);

  useEffect(() => {
    const container = containerRef.current;
    if (!container || !supportsWebGL()) {
      setWebglUnavailable(true);
      return;
    }

    let map: MapLibreMap;
    try {
      map = new MapLibreMap({
        container,
        style: OPENFREEMAP_STYLE_URL,
        center: [center.lon, center.lat],
        zoom: center.zoom,
        attributionControl: { compact: false },
      });
    } catch {
      setWebglUnavailable(true);
      return;
    }

    map.addControl(new NavigationControl({ showCompass: false }), "top-right");

    map.on("load", () => {
      if (!map.getSource(NEARBY_SOURCE_ID)) {
        map.addSource(NEARBY_SOURCE_ID, {
          type: "geojson",
          data: geoJson,
        });
      }
      if (!map.getLayer(NEARBY_LAYER_ID)) {
        map.addLayer({
          id: NEARBY_LAYER_ID,
          type: "circle",
          source: NEARBY_SOURCE_ID,
          paint: {
            "circle-radius": 7,
            "circle-color": [
              "case",
              ["!", ["get", "is_open"]],
              "#fffefa",
              ["get", "is_same"],
              "#205747",
              "#6c757d",
            ],
            "circle-stroke-width": 2.5,
            "circle-stroke-color": ["case", ["get", "is_same"], "#205747", "#6c757d"],
          },
        });
      }

      map.on("mouseenter", NEARBY_LAYER_ID, () => {
        map.getCanvas().style.cursor = "pointer";
      });
      map.on("mouseleave", NEARBY_LAYER_ID, () => {
        map.getCanvas().style.cursor = "";
      });
      map.on("click", NEARBY_LAYER_ID, (event) => {
        const feature = event.features?.[0];
        if (!feature || feature.geometry.type !== "Point") {
          return;
        }
        const props = feature.properties as unknown as FeatureProps;
        const coords = feature.geometry.coordinates as [number, number];

        const content = document.createElement("div");
        const title = document.createElement("strong");
        title.textContent = props.service_type || props.service_name;
        const meta = document.createElement("div");
        meta.textContent = `${props.status} · ${props.requested_date} (${formatReportedAgo(
          Number(props.days_ago),
        )})`;
        const dist = document.createElement("div");
        dist.textContent = formatDistance(Number(props.distance_m));
        content.append(title, meta, dist);

        popupRef.current?.remove();
        popupRef.current = new Popup({ offset: 10 })
          .setLngLat(coords)
          .setDOMContent(content)
          .addTo(map);
      });

      setMapReady(true);
    });

    map.on("error", () => {
      // Keep existing layers/markers functional even if remote vector tiles fail to fetch.
    });

    map.on("click", (event) => {
      if (!onPickRef.current) {
        return;
      }
      const hitReports = map.getLayer(NEARBY_LAYER_ID)
        ? map.queryRenderedFeatures(event.point, { layers: [NEARBY_LAYER_ID] })
        : [];
      if (hitReports.length > 0) {
        return;
      }
      onPickRef.current({
        lat: Number(event.lngLat.lat.toFixed(4)),
        lon: Number(event.lngLat.lng.toFixed(4)),
      });
    });

    mapRef.current = map;

    return () => {
      popupRef.current?.remove();
      photoMarkerRef.current?.remove();
      map.remove();
      mapRef.current = null;
      setMapReady(false);
    };
    // Initialize MapLibre once on mount; subsequent updates mutate source/camera directly.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  useEffect(() => {
    const map = mapRef.current;
    if (!map) {
      return;
    }

    map.jumpTo({ center: [center.lon, center.lat], zoom: center.zoom });

    photoMarkerRef.current?.remove();
    photoMarkerRef.current = null;

    if (location) {
      const el = document.createElement("div");
      el.setAttribute("aria-label", "Photo location");
      el.style.width = "16px";
      el.style.height = "16px";
      el.style.borderRadius = "50%";
      el.style.background = "#89391f";
      el.style.border = "3px solid #fffefa";
      el.style.boxShadow = "0 1px 4px rgba(0,0,0,0.35)";
      photoMarkerRef.current = new Marker({ element: el })
        .setLngLat([location.lon, location.lat])
        .addTo(map);
    }

    if (mapReady) {
      const source = map.getSource(NEARBY_SOURCE_ID) as GeoJSONSource | undefined;
      source?.setData(geoJson);
    }
  }, [center, geoJson, location, mapReady]);

  return (
    <section className="card" aria-labelledby="map-heading">
      <p className="card-kicker">Nearby context map</p>
      <h2 id="map-heading" className="card-title">
        {location ? `ZIP ${location.zipCode || "Philadelphia"} area` : "Philadelphia"}
      </h2>

      <div className="map-shell">
        {webglUnavailable ? (
          <div className="map-fallback-box" data-testid="map-fallback">
            <p style={{ marginTop: 0 }}>
              Interactive vector map requires WebGL2. Showing coordinate summary instead.
            </p>
            <p className="mono">
              Center: {center.lat.toFixed(4)}, {center.lon.toFixed(4)}
            </p>
            <p>
              Nearby points loaded:{" "}
              <span className="mono">{geoJson.features.length}</span> (within{" "}
              <span className="mono">{nearby?.radius_m ?? 200} m</span>)
            </p>
            {onPickLocation ? (
              <button
                type="button"
                className="btn"
                onClick={() => onPickLocation({ lat: 39.945, lon: -75.229 })}
              >
                Use Woodland Ave &amp; S 49th St pin
              </button>
            ) : null}
          </div>
        ) : (
          <div ref={containerRef} className="map-canvas" data-testid="map-canvas" />
        )}
      </div>

      <div className="map-legend" aria-label="Map marker legend">
        <span className="legend-item">
          <span className="legend-dot legend-dot--photo" aria-hidden="true" />
          Photo location
        </span>
        <span className="legend-item">
          <span className="legend-dot legend-dot--same-open" aria-hidden="true" />
          Same category (open)
        </span>
        <span className="legend-item">
          <span className="legend-dot legend-dot--same-closed" aria-hidden="true" />
          Same category (closed)
        </span>
        <span className="legend-item">
          <span className="legend-dot legend-dot--related" aria-hidden="true" />
          Related report
        </span>
      </div>

      <p className="muted" style={{ margin: "0.55rem 0 0" }}>
        Points show rounded public 311 coordinates (no street addresses or fake ZIP polygons).
        Tiles:{" "}
        <a href="https://openfreemap.org" target="_blank" rel="noopener noreferrer">
          OpenFreeMap
        </a>{" "}
        /{" "}
        <a href="https://www.openstreetmap.org/copyright" target="_blank" rel="noopener noreferrer">
          © OpenStreetMap contributors
        </a>
        .
      </p>
    </section>
  );
}
