import { useEffect, useState } from "react";
import { openEventStream } from "./api";
import { createSSEParser } from "./sse";

// One connection for the mounted workspace; abort on view change or logout.
export function useLiveEvents(topic, onChange, onLogout) {
  const [live, setLive] = useState(false);
  useEffect(() => {
    let active = true;
    let controller, retryTimer, watchdog, refreshTimer;
    let delay = 1000;
    function refresh() {
      if (!active || refreshTimer) return;
      refreshTimer = setTimeout(() => {
        refreshTimer = null;
        if (active) onChange();
      }, 250);
    }
    function watch() {
      clearTimeout(watchdog);
      // Server heartbeat every 10 seconds. Recover even if a connection
      // silently stalls instead of reporting an error.
      watchdog = setTimeout(() => controller?.abort(), 25000);
    }
    async function connect() {
      if (!active) return;
      controller = new AbortController();
      let reader;
      try {
        watch();
        const response = await openEventStream(controller.signal);
        if (!active) return;
        reader = response.body.getReader();
        const decoder = new TextDecoder();
        const parse = createSSEParser((event, raw) => {
          if (!active) return;
          if (event === "ready") {
            setLive(true);
            delay = 1000;
            refresh(); // resync after every successful subscription
          } else if (event === "unavailable") {
            throw new Error("Realtime unavailable");
          } else if (event === "change") {
            let payload;
            try { payload = JSON.parse(raw); } catch { return; }
            if (payload.topic === topic) refresh();
          }
        });
        while (active) {
          const {done,value} = await reader.read();
          if (done) break;
          watch();
          parse(decoder.decode(value, {stream:true}));
        }
      } catch (err) {
        if (active && (err.status === 401 || err.status === 403)) {
          onLogout();
          active = false;
        }
      } finally {
        clearTimeout(watchdog);
        controller.abort();
        if (reader) {
          try { await reader.cancel(); } catch {}
          reader.releaseLock();
        }
        if (active) {
          setLive(false);
          retryTimer = setTimeout(connect, delay);
          delay = Math.min(delay * 2, 15000);
        }
      }
    }
    setLive(false);
    connect();
    return () => {
      active = false;
      clearTimeout(retryTimer);
      clearTimeout(watchdog);
      clearTimeout(refreshTimer);
      controller?.abort();
    };
  }, [topic, onChange, onLogout]);
  return live;
}
