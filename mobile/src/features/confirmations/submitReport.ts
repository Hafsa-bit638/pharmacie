import { ApiError } from '../../api/client';
import type { sendConfirmation } from '../../api/client';
import type { ConfirmationStatus, Position } from '../../api/types';
import { feedbackForError, feedbackForSent, type ReportFeedback } from './reportFeedback';

export type SubmitDeps = {
  send: typeof sendConfirmation;
  locate: () => Promise<{ position: Position }>;
};

export type SubmitOutcome = ReportFeedback & { sent: boolean };

/**
 * One report, from the tap to the message to show. Never throws.
 *
 *  - switch ON  : take the real position, ask the server to verify it.
 *  - switch OFF : send as before. If the server runs in production mode (DEMO_MODE=0) it answers
 *                 "location_required": ask for the position ONCE and send again with verification.
 * Nothing is sent when the position cannot be obtained, and a refusal is never retried.
 */
export async function submitReport(
  pharmacyId: number, status: ConfirmationStatus, verify: boolean, deps: SubmitDeps,
): Promise<SubmitOutcome> {
  try {
    if (verify) {
      const { position } = await deps.locate();
      return done(await deps.send(pharmacyId, status, undefined, { verify: true, position }));
    }
    try {
      return done(await deps.send(pharmacyId, status, undefined, {}));
    } catch (error) {
      if (!(error instanceof ApiError && error.code === 'location_required')) throw error;
      const { position } = await deps.locate();
      return done(await deps.send(pharmacyId, status, undefined, { verify: true, position }));
    }
  } catch (error) {
    return { ...feedbackForError(error), sent: false };
  }
}

function done(result: Awaited<ReturnType<typeof sendConfirmation>>): SubmitOutcome {
  return { ...feedbackForSent(result), sent: true };
}
