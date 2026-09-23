import { useEffect, useRef, useState } from "react";
import type { EventEnvelope } from "../types";

const WS_URL = import.meta.env.VITE_WS_URL ?? "ws://localhost:8000/ws/live";

export function useLiveFeed(onEvent: (event: EventEnvelope) => void) {
  const [status, setStatus] = useState<"connecting" | "open" | "closed">("connecting");
  const callbackRef = useRef(onEvent);
  callbackRef.current = onEvent;

  useEffect(() => {
    let socket: WebSocket | null = null;
    let reconnectTimer: number | null = null;
    let pingTimer: number | null = null;
    let disposed = false;

    const connect = () => {
      if (disposed) return;
      setStatus("connecting");
      socket = new WebSocket(WS_URL);
      socket.onopen = () => {
        if (disposed) return;
        setStatus("open");
        pingTimer = window.setInterval(() => {
          if (socket?.readyState === WebSocket.OPEN) socket.send("ping");
        }, 20_000);
      };
      socket.onmessage = (message) => {
        if (disposed) return;
        let parsed: EventEnvelope;
        try {
          parsed = JSON.parse(message.data as string) as EventEnvelope;
          if (!parsed || typeof parsed.event_type !== "string" || !parsed.payload) return;
        } catch {
          return;
        }
        if (parsed.event_type === "snapshot" && Array.isArray(parsed.payload)) {
          for (const event of parsed.payload as unknown as EventEnvelope[]) callbackRef.current(event);
        } else {
          callbackRef.current(parsed);
        }
      };
      socket.onerror = () => socket?.close();
      socket.onclose = () => {
        if (disposed) return;
        setStatus("closed");
        if (pingTimer !== null) window.clearInterval(pingTimer);
        reconnectTimer = window.setTimeout(connect, 2_000);
      };
    };

    connect();
    return () => {
      disposed = true;
      if (reconnectTimer !== null) window.clearTimeout(reconnectTimer);
      if (pingTimer !== null) window.clearInterval(pingTimer);
      socket?.close();
    };
  }, []);

  return status;
}
