import { useCallback, useEffect, useRef, useState } from 'react';

/**
 * Calls `load` now, then every `intervalMs`, as long as the screen is mounted.
 * This is how the screens see a new report or a new duty window without any button.
 */
export function usePolling<T>(load: () => Promise<T>, intervalMs: number) {
  const [data, setData] = useState<T | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);

  // Keep the latest `load` without restarting the timer each time the screen re-renders.
  const loadRef = useRef(load);
  loadRef.current = load;
  const inFlight = useRef(false);
  const mounted = useRef(false);

  const refresh = useCallback(async () => {
    if (inFlight.current) return;
    inFlight.current = true;
    try {
      const next = await loadRef.current();
      if (mounted.current) {
        setData(next);
        setError(null);
      }
    } catch (e) {
      if (mounted.current) {
        // Keep the previous data on screen: a short network hiccup should not empty the screen.
        setError(e instanceof Error ? e.message : String(e));
      }
    } finally {
      inFlight.current = false;
      if (mounted.current) setLoading(false);
    }
  }, []);

  useEffect(() => {
    mounted.current = true;
    refresh();
    const timer = setInterval(refresh, intervalMs);
    return () => {
      mounted.current = false;
      clearInterval(timer);
    };
  }, [refresh, intervalMs]);

  return { data, error, loading, refresh };
}
