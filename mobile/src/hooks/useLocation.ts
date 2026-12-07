import { useMemo } from 'react';

import type { Position } from '../api/types';

export const LOCATION_TIMEOUT_MS = 15000;
export const LOW_ACCURACY_METERS = 100;

const MESSAGES = {
  permission_denied: 'La localisation a été refusée. Autorisez-la pour utiliser votre position, ou choisissez la démonstration.',
  permission_blocked: 'La permission ne peut plus être demandée. Autorisez la localisation dans les réglages, puis appuyez sur Réessayer.',
  services_disabled: 'La localisation est désactivée sur le téléphone. Activez-la, puis appuyez sur Réessayer.',
  unavailable: 'Votre position est indisponible pour le moment. Réessayez ou choisissez la position de démo.',
  location_timeout: 'Votre position n’a pas été obtenue en 15 secondes. Vous pouvez réessayer.',
  settings_failed: 'Impossible d’ouvrir les réglages. Ouvrez-les manuellement depuis les paramètres du téléphone, puis réessayez.',
  location_cancelled: 'La localisation a été interrompue.',
} as const;

export class LocationError extends Error {
  constructor(public readonly code: keyof typeof MESSAGES) {
    super(MESSAGES[code]);
    this.name = 'LocationError';
  }
}

export type LocatedPosition = {
  position: Position;
  accuracy_m: number | null;
  approximate: boolean;
};
export type LocationPhase = 'permission' | 'position';

export type ForegroundPermission = {
  granted: boolean;
  canAskAgain: boolean;
  android?: { accuracy?: string };
  ios?: { accuracy?: string };
};
export type NativeFix = {
  coords: { latitude: number; longitude: number; accuracy?: number | null };
};
export type LocationAdapter = {
  getForegroundPermissionsAsync(): Promise<ForegroundPermission>;
  requestForegroundPermissionsAsync(): Promise<ForegroundPermission>;
  hasServicesEnabledAsync(): Promise<boolean>;
  getCurrentPositionAsync(): Promise<NativeFix>;
};
export type LocationClock = {
  setTimeout(callback: () => void, delay: number): unknown;
  clearTimeout(handle: unknown): void;
};

const realClock: LocationClock = {
  setTimeout: (callback, delay) => setTimeout(callback, delay),
  clearTimeout: (handle) => clearTimeout(handle as ReturnType<typeof setTimeout>),
};

async function loadNativeLocation(): Promise<LocationAdapter> {
  // Lazy import: creating the hook/session never requests a permission or fix.
  const location = await import('expo-location');
  return {
    getForegroundPermissionsAsync: location.getForegroundPermissionsAsync,
    requestForegroundPermissionsAsync: location.requestForegroundPermissionsAsync,
    hasServicesEnabledAsync: location.hasServicesEnabledAsync,
    getCurrentPositionAsync: () => location.getCurrentPositionAsync({
      accuracy: location.Accuracy.High,
      mayShowUserSettingsDialog: false,
    }),
  };
}

async function openNativeSettings() {
  const { Linking } = await import('react-native');
  await Linking.openSettings();
}

/** One-shot foreground acquisition. No history, last-known fallback or logging. */
export function createLocationService({
  loadAdapter = loadNativeLocation,
  openSettings = openNativeSettings,
  clock = realClock,
}: {
  loadAdapter?: () => Promise<LocationAdapter>;
  openSettings?: () => Promise<void>;
  clock?: LocationClock;
} = {}) {
  function waitFor<T>(work: (isActive: () => boolean) => Promise<T>, signal?: AbortSignal, timeout?: number): Promise<T> {
    return new Promise((resolve, reject) => {
      let settled = false;
      let timer: unknown;
      const finish = (action: () => void) => {
        if (settled) return;
        settled = true;
        if (timer !== undefined) clock.clearTimeout(timer);
        signal?.removeEventListener('abort', cancel);
        action();
      };
      const cancel = () => finish(() => reject(new LocationError('location_cancelled')));
      if (signal?.aborted) { cancel(); return; }
      signal?.addEventListener('abort', cancel, { once: true });
      if (timeout !== undefined) {
        timer = clock.setTimeout(() => finish(() => reject(new LocationError('location_timeout'))), timeout);
      }
      // An uncancellable native request may finish later: finish ignores that result.
      Promise.resolve().then(() => {
        if (settled) throw new LocationError('location_cancelled');
        return work(() => !settled);
      }).then(
        (value) => finish(() => resolve(value)),
        (error: unknown) => finish(() => reject(error)),
      );
    });
  }

  return {
    async locate(signal?: AbortSignal, onPhase?: (phase: LocationPhase) => void): Promise<LocatedPosition> {
      try {
        onPhase?.('permission');
        const adapter = await waitFor(loadAdapter, signal);
        // Read again on EVERY attempt, including after a visit to Settings.
        let permission = await waitFor(() => adapter.getForegroundPermissionsAsync(), signal);
        if (!permission.granted) {
          if (!permission.canAskAgain) throw new LocationError('permission_blocked');
          permission = await waitFor(() => adapter.requestForegroundPermissionsAsync(), signal);
        }
        if (!permission.granted) {
          throw new LocationError(permission.canAskAgain ? 'permission_denied' : 'permission_blocked');
        }

        // The 15-second deadline starts ONLY after the permission response.
        onPhase?.('position');
        const fix = await waitFor(async (isActive) => {
          if (!await adapter.hasServicesEnabledAsync()) throw new LocationError('services_disabled');
          if (!isActive() || signal?.aborted) throw new LocationError('location_cancelled');
          return adapter.getCurrentPositionAsync();
        }, signal, LOCATION_TIMEOUT_MS);
        // No field of a late native fix is read: the deadline rejects before here.
        const { latitude, longitude, accuracy } = fix.coords;
        if (!Number.isFinite(latitude) || Math.abs(latitude) > 90
          || !Number.isFinite(longitude) || Math.abs(longitude) > 180) {
          throw new LocationError('unavailable');
        }
        const accuracy_m = typeof accuracy === 'number' && Number.isFinite(accuracy) && accuracy > 0
          ? accuracy : null;
        return {
          position: { latitude, longitude },
          accuracy_m,
          approximate: permission.android?.accuracy === 'coarse' || permission.ios?.accuracy === 'reduced'
            || (accuracy_m !== null && accuracy_m > LOW_ACCURACY_METERS),
        };
      } catch (error) {
        // Do not retain native error text, payloads, coordinates or causes.
        throw error instanceof LocationError ? error : new LocationError('unavailable');
      }
    },
    async openSettings(): Promise<void> {
      try { await openSettings(); }
      catch { throw new LocationError('settings_failed'); }
    },
  };
}

export function useLocation() {
  return useMemo(() => createLocationService(), []);
}
