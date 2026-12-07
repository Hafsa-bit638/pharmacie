import type { NearestPharmacy } from '../../api/types';

type Destination = Pick<NearestPharmacy, 'phone' | 'latitude' | 'longitude'>;
export type ExternalAction = 'call' | 'navigate' | 'whatsapp';
export type ActionState = {
  pending: ExternalAction | null;
  error: { message: string; value: string | null } | null;
};

/** Only dialable digits and an optional leading +; never USSD, extensions or URI parameters. */
export function buildCallUrl(phone: string | null | undefined): string | null {
  const number = phone?.trim().replace(/[\s().-]/g, '');
  return number && /^\+?\d+$/.test(number) ? `tel:${number}` : null;
}

export function buildNavigationUrl(latitude: number, longitude: number): string | null {
  if (!Number.isFinite(latitude) || Math.abs(latitude) > 90
    || !Number.isFinite(longitude) || Math.abs(longitude) > 180) return null;
  // Google Maps expects latitude,longitude; URLSearchParams encodes the comma.
  const query = new URLSearchParams({ api: '1', destination: `${latitude},${longitude}` });
  return `https://www.google.com/maps/dir/?${query.toString()}`;
}

/** wa.me opens WhatsApp's contact picker with the message ready to send (no phone number needed). */
export function buildWhatsAppUrl(text: string | null | undefined): string | null {
  const message = text?.trim();
  return message ? `https://wa.me/?text=${encodeURIComponent(message)}` : null;
}

/** "Pharmacie ouverte : X, 1,40 km. Adresse : … Itinéraire : <lien Google Maps>" */
export function buildShareText(
  pharmacy: Pick<NearestPharmacy, 'name' | 'address' | 'latitude' | 'longitude'>, distanceText: string,
): string {
  const link = buildNavigationUrl(pharmacy.latitude, pharmacy.longitude);
  const parts = [`Pharmacie ouverte : ${pharmacy.name}, ${distanceText}.`];
  if (pharmacy.address.trim()) parts.push(`Adresse : ${pharmacy.address.trim()}.`);
  if (link) parts.push(`Itinéraire : ${link}`);
  return parts.join(' ');
}

async function nativeOpenUrl(url: string): Promise<void> {
  const { Linking } = await import('react-native');
  // openURL, not a direct-call API. No CALL_PHONE permission is requested.
  // Do not preflight canOpenURL: platform query restrictions can give false negatives.
  await Linking.openURL(url);
}

export const ROUTE_ATTRIBUTION = {
  osm: 'https://www.openstreetmap.org/copyright',
  osrm: 'https://project-osrm.org/',
  fix: 'https://www.openstreetmap.org/fixthemap',
} as const;

export async function openAttribution(kind: keyof typeof ROUTE_ATTRIBUTION, openUrl = nativeOpenUrl): Promise<boolean> {
  try { await openUrl(ROUTE_ATTRIBUTION[kind]); return true; }
  catch { return false; }
}

/** Per-result state. Injectable opener keeps tests independent of the device. */
export function createExternalActions(destination: Destination, openUrl = nativeOpenUrl) {
  const phone = destination.phone?.trim() || null;
  const callUrl = buildCallUrl(phone);
  const navigationUrl = buildNavigationUrl(destination.latitude, destination.longitude);
  let state: ActionState = { pending: null, error: null };
  let attempt = 0;
  const listeners = new Set<() => void>();
  function publish(next: ActionState) {
    state = next;
    listeners.forEach(listener => listener());
  }

  return {
    getSnapshot: () => state,
    subscribe(listener: () => void) {
      listeners.add(listener);
      return () => { listeners.delete(listener); };
    },
    async run(action: ExternalAction, text?: string | null): Promise<boolean> {
      const whatsappUrl = action === 'whatsapp' ? buildWhatsAppUrl(text) : null;
      if (state.pending || (action === 'call' && !phone) || (action === 'whatsapp' && !whatsappUrl)) return false;
      const token = ++attempt;
      const url = action === 'call' ? callUrl : action === 'whatsapp' ? whatsappUrl : navigationUrl;
      publish({ pending: action, error: null });
      try {
        if (!url) throw new Error('Invalid action target');
        await openUrl(url);
        return token === attempt;
      } catch {
        if (token === attempt) {
          publish({ pending: action, error: {
            message: action === 'call'
              ? 'Impossible d’ouvrir le composeur. Vous pouvez sélectionner et copier ce numéro.'
              : action === 'whatsapp'
                ? 'Impossible d’ouvrir WhatsApp. Vous pouvez sélectionner et copier ce message.'
                : navigationUrl
                  ? 'Impossible d’ouvrir Google Maps ou le navigateur. Vous pouvez sélectionner et copier ce lien.'
                  : 'Les coordonnées de cette pharmacie ne permettent pas d’ouvrir un itinéraire.',
            value: action === 'call' ? phone : action === 'whatsapp' ? text?.trim() ?? null : navigationUrl,
          } });
        }
        return false;
      } finally {
        if (token === attempt) publish({ ...state, pending: null });
      }
    },
    releasePending() {
      // Release on return even if native opening is unresolved. A new run changes
      // the token; only then are old completions ignored. Otherwise keep useful errors.
      if (state.pending) publish({ ...state, pending: null });
    },
  };
}
