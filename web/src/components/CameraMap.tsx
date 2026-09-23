import "maplibre-gl/dist/maplibre-gl.css";
import maplibregl, { type Map as MapLibreMap, type Marker } from "maplibre-gl";
import { useEffect, useRef } from "react";
import type { Camera } from "../types";

type CameraMapProps = {
  cameras: Camera[];
  selectedId: string | null;
  onSelect: (cameraId: string) => void;
};

export function CameraMap({ cameras, selectedId, onSelect }: CameraMapProps) {
  const containerRef = useRef<HTMLDivElement | null>(null);
  const mapRef = useRef<MapLibreMap | null>(null);
  const markersRef = useRef<Marker[]>([]);

  useEffect(() => {
    if (!containerRef.current || mapRef.current) return;
    const first = cameras.find((camera) => camera.longitude !== null && camera.latitude !== null);
    const map = new maplibregl.Map({
      container: containerRef.current,
      style: "https://demotiles.maplibre.org/style.json",
      center: first ? [first.longitude!, first.latitude!] : [13.405, 52.52],
      zoom: 13.5,
      attributionControl: false,
    });
    map.addControl(new maplibregl.NavigationControl({ showCompass: false }), "top-right");
    mapRef.current = map;
    return () => {
      map.remove();
      mapRef.current = null;
    };
  }, [cameras]);

  useEffect(() => {
    const map = mapRef.current;
    if (!map) return;
    markersRef.current.forEach((marker) => marker.remove());
    markersRef.current = cameras
      .filter((camera) => camera.longitude !== null && camera.latitude !== null)
      .map((camera) => {
        const element = document.createElement("button");
        element.className = `camera-marker${camera.camera_id === selectedId ? " camera-marker--selected" : ""}`;
        element.title = `${camera.name} — ${camera.status}`;
        element.setAttribute("aria-label", `Select ${camera.name}`);
        element.onclick = () => onSelect(camera.camera_id);
        return new maplibregl.Marker({ element })
          .setLngLat([camera.longitude!, camera.latitude!])
          .addTo(map);
      });
  }, [cameras, onSelect, selectedId]);

  return <div ref={containerRef} className="camera-map" aria-label="Camera map" />;
}
