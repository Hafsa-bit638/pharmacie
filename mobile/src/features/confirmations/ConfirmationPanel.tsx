import { useState } from 'react';
import { Alert, Pressable, StyleSheet, Switch, Text, View } from 'react-native';

import { sendConfirmation } from '../../api/client';
import type { ConfirmationStatus } from '../../api/types';
import { useLocation } from '../../hooks/useLocation';
import { colors, radii, spacing, typography } from '../../theme';
import { submitReport } from './submitReport';
import { useVerificationEnabled, verificationStore } from './verificationStore';

const reportColors = { open: '#207a45', closed: '#a8322a' };

type Props = {
  pharmacyId: number;
  onSent?: (status: ConfirmationStatus) => void;
  /** Show the demo switch "Vérification de position" (the value is shared by the whole app). */
  showVerificationSwitch?: boolean;
};

export function ConfirmationPanel({ pharmacyId, onSent, showVerificationSwitch = false }: Props) {
  const [sending, setSending] = useState<ConfirmationStatus | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const verify = useVerificationEnabled();
  const location = useLocation();

  async function send(status: ConfirmationStatus) {
    if (sending) return;
    setSending(status);
    setNotice(null);
    setError(null);
    const outcome = await submitReport(pharmacyId, status, verify, {
      send: sendConfirmation,
      locate: () => location.locate(),
    });
    setSending(null);
    if (outcome.popup) Alert.alert(outcome.title, outcome.message, [{ text: 'OK' }]);
    if (outcome.kind === 'error') setError(outcome.message);
    else if (outcome.sent) {
      if (!outcome.popup) setNotice(outcome.message);
      onSent?.(status);
    }
  }

  return (
    <View style={styles.container}>
      <Text style={styles.label}>La pharmacie est-elle ouverte ?</Text>
      <View style={styles.buttons}>
        {(['open', 'closed'] as const).map((status) => {
          const label = status === 'open' ? 'Elle est ouverte' : 'Elle est fermée';
          return (
            <Pressable
              key={status}
              accessibilityRole="button"
              accessibilityState={{ disabled: sending !== null, busy: sending === status }}
              disabled={sending !== null}
              onPress={() => { void send(status); }}
              style={({ pressed }) => [
                styles.button,
                { borderColor: reportColors[status] },
                pressed && styles.pressed,
                sending !== null && styles.disabled,
              ]}
            >
              <Text style={[styles.buttonText, { color: reportColors[status] }]}>
                {sending === status ? (verify ? 'Vérification…' : 'Envoi…') : label}
              </Text>
            </Pressable>
          );
        })}
      </View>
      {showVerificationSwitch ? (
        <View style={styles.switchBox}>
          <View style={styles.switchRow}>
            <Text style={styles.switchLabel}>Vérification de position (démo)</Text>
            <Switch
              accessibilityLabel="Vérification de position, réservée à la démonstration"
              value={verify}
              onValueChange={verificationStore.set}
              trackColor={{ true: colors.primary }}
            />
          </View>
          <Text style={styles.switchHelp}>
            {verify
              ? 'Activée : le signalement n’est accepté que si vous êtes à proximité de la pharmacie.'
              : 'Désactivée : le signalement est accepté sans contrôle de distance.'}
          </Text>
        </View>
      ) : null}
      {notice ? <Text accessibilityLiveRegion="polite" style={styles.notice}>{notice}</Text> : null}
      {error ? <Text accessibilityRole="alert" style={styles.error}>{error}</Text> : null}
    </View>
  );
}

const styles = StyleSheet.create({
  container: { gap: spacing.sm },
  label: { ...typography.label, color: colors.secondaryText },
  buttons: { flexDirection: 'row', flexWrap: 'wrap', gap: spacing.sm },
  button: {
    flexGrow: 1, flexShrink: 1, flexBasis: 140, minHeight: 48, padding: spacing.md,
    borderRadius: radii.control, borderWidth: 1, backgroundColor: colors.surface,
    alignItems: 'center', justifyContent: 'center',
  },
  pressed: { backgroundColor: colors.primarySoft },
  disabled: { opacity: 0.6 },
  buttonText: { ...typography.action, textAlign: 'center' },
  notice: { ...typography.caption, color: colors.primary },
  error: { ...typography.caption, color: colors.error },
  switchBox: { gap: spacing.xs, paddingTop: spacing.sm, borderTopWidth: 1, borderTopColor: colors.border },
  switchRow: { flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between', gap: spacing.md },
  switchLabel: { ...typography.label, color: colors.text, flexShrink: 1 },
  switchHelp: { ...typography.caption, color: colors.secondaryText },
});
