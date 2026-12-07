import { useSyncExternalStore } from 'react';

/**
 * The demo switch "Vérification de position". It lives OUTSIDE any component on purpose: after a
 * report the result screen searches again and the confirmation panel is unmounted, so a local
 * state would silently flip back to "off".
 */
let enabled = false;
const listeners = new Set<() => void>();

export const verificationStore = {
  get: () => enabled,
  set(value: boolean) {
    if (value === enabled) return;
    enabled = value;
    listeners.forEach((listener) => listener());
  },
  subscribe(listener: () => void) {
    listeners.add(listener);
    return () => { listeners.delete(listener); };
  },
};

export function useVerificationEnabled(): boolean {
  return useSyncExternalStore(verificationStore.subscribe, verificationStore.get, verificationStore.get);
}
