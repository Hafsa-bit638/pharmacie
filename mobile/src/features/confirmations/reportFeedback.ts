import { ApiError } from '../../api/client';
import type { ConfirmationResult } from '../../api/types';
import { LocationError } from '../../hooks/useLocation';
import { formatDistance } from '../nearest/routeFormatting';

/**
 * What to tell the user after a report. Pure functions, so every message is unit-tested.
 *  - sent    : the server accepted the report (a pop-up only when the location was verified)
 *  - refused : the location check said no (too far, or no position) -> always a pop-up
 *  - error   : network/server problem -> inline error text
 */
export type ReportFeedback = {
  kind: 'sent' | 'refused' | 'error';
  popup: boolean;
  title: string;
  message: string;
};

const QUORUM_NOTE = ' Une pharmacie n’est retirée des résultats qu’après plusieurs signalements « fermée » de personnes différentes.';

export function feedbackForSent(result: ConfirmationResult): ReportFeedback {
  const note = result.status === 'closed' ? QUORUM_NOTE : '';
  if (result.verified && result.distance_m !== null) {
    return {
      kind: 'sent', popup: true, title: 'Signalement vérifié',
      message: `Vous êtes à ${formatDistance(result.distance_m)} de la pharmacie. Votre signalement a été transmis.${note}`,
    };
  }
  return {
    kind: 'sent', popup: false, title: 'Signalement transmis',
    message: `Signalement transmis. Il sera pris en compte après traitement.${note}`,
  };
}

export function feedbackForError(error: unknown): ReportFeedback {
  if (error instanceof ApiError && error.code === 'too_far' && error.details) {
    return {
      kind: 'refused', popup: true, title: 'Signalement refusé',
      message: `Vous êtes à ${formatDistance(error.details.distance_m)} de la pharmacie. `
        + `Il faut être à moins de ${formatDistance(error.details.radius_m)} pour signaler son état.`,
    };
  }
  if (error instanceof LocationError || (error instanceof ApiError && error.code === 'location_required')) {
    return {
      kind: 'refused', popup: true, title: 'Position nécessaire',
      message: 'Activez la localisation pour vérifier votre signalement.',
    };
  }
  return {
    kind: 'error', popup: false, title: 'Signalement non envoyé',
    message: error instanceof ApiError ? error.message : 'Le signalement n’a pas pu être envoyé.',
  };
}
