import { useEffect, useMemo, useSyncExternalStore } from 'react';
import { AppState, Pressable, StyleSheet, Text, View } from 'react-native';

import type { DrivingRoute, NearestPharmacy } from '../../api/types';
import { FreshnessLabel } from '../confirmations/FreshnessLabel';
import { buildShareText, createExternalActions } from './externalActions';
import { formatDistance, formatMinutes } from './routeFormatting';
import { colors, radii, spacing, typography } from '../../theme';

export function PharmacyCard({ pharmacy, route }: { pharmacy: NearestPharmacy; route?: DrivingRoute | null }) {
  // A new result gets a new action state, including when the pharmacy ID is unchanged.
  const actions = useMemo(() => createExternalActions(pharmacy), [pharmacy]);
  const state = useSyncExternalStore(actions.subscribe, actions.getSnapshot, actions.getSnapshot);
  const phone = pharmacy.phone?.trim() || null;
  const busy = state.pending !== null;
  useEffect(() => {
    let previous = AppState.currentState;
    const subscription = AppState.addEventListener('change', next => {
      if (next === 'active' && (previous === 'background' || previous === 'inactive')) {
        actions.releasePending();
      }
      previous = next;
    });
    return () => { subscription.remove(); actions.releasePending(); };
  }, [actions]);
  const distance = formatDistance(route?.distance_m ?? pharmacy.distance_m);
  const shareText = buildShareText(pharmacy, distance);

  return (
    <View style={styles.card}>
      <Text style={styles.eyebrow}>LA PLUS PROCHE</Text>
      <Text accessibilityRole="header" style={styles.name}>{pharmacy.name}</Text>
      <View style={styles.distanceBlock}>
        <Text style={styles.distance}>{distance}</Text>
        <Text style={styles.caption}>{route ? 'par la route · voiture' : 'à vol d’oiseau'}</Text>
        {route ? <>
          <Text style={styles.value}>Durée estimée : {formatMinutes(route.duration_s)} · hors trafic</Text>
          <Text style={styles.caption}>{formatDistance(pharmacy.distance_m)} à vol d’oiseau</Text>
        </> : null}
      </View>
      <View style={styles.details}>
        <Text style={styles.label}>Adresse</Text>
        <Text selectable style={styles.value}>{pharmacy.address}</Text>
        <Text style={styles.label}>Téléphone</Text>
        <Text selectable style={styles.value}>{phone || 'non disponible'}</Text>
      </View>
      <FreshnessLabel status={pharmacy.last_status} minutesAgo={pharmacy.minutes_ago} />
      {pharmacy.closed_reports > 0 ? (
        <Text accessibilityRole="alert" style={styles.warning}>
          {pharmacy.closed_reports === 1
            ? 'Une personne a signalé cette pharmacie fermée récemment'
            : `${pharmacy.closed_reports} personnes ont signalé cette pharmacie fermée récemment`}
          {' · appelez avant de vous déplacer.'}
        </Text>
      ) : null}
      {phone === '0000000000' ? (
        <Text style={styles.caption}>Numéro fictif de démonstration : ne lancez pas l’appel.</Text>
      ) : null}
      <View style={styles.actions}>
        <Pressable accessibilityRole="button" accessibilityLabel="Appeler la pharmacie"
          disabled={!phone || busy} accessibilityState={{ disabled: !phone || busy, busy: state.pending === 'call' }}
          onPress={() => { void actions.run('call'); }}
          style={({ pressed }) => [styles.button, pressed && styles.buttonPressed, (!phone || busy) && styles.buttonDisabled]}>
          <Text style={[styles.buttonText, (!phone || busy) && styles.disabledText]}>{state.pending === 'call' ? 'Ouverture…' : 'Appeler'}</Text>
        </Pressable>
        <Pressable accessibilityRole="button" accessibilityLabel="Naviguer vers la pharmacie"
          disabled={busy} accessibilityState={{ disabled: busy, busy: state.pending === 'navigate' }}
          onPress={() => { void actions.run('navigate'); }}
          style={({ pressed }) => [styles.button, styles.secondaryButton, pressed && styles.secondaryPressed, busy && styles.buttonDisabled]}>
          <Text style={[styles.secondaryText, busy && styles.disabledText]}>{state.pending === 'navigate' ? 'Ouverture…' : 'Naviguer'}</Text>
        </Pressable>
        <Pressable accessibilityRole="button" accessibilityLabel="Partager cette pharmacie sur WhatsApp"
          disabled={busy} accessibilityState={{ disabled: busy, busy: state.pending === 'whatsapp' }}
          onPress={() => { void actions.run('whatsapp', shareText); }}
          style={({ pressed }) => [styles.button, styles.secondaryButton, pressed && styles.secondaryPressed, busy && styles.buttonDisabled]}>
          <Text style={[styles.secondaryText, busy && styles.disabledText]}>{state.pending === 'whatsapp' ? 'Ouverture…' : 'Partager sur WhatsApp'}</Text>
        </Pressable>
      </View>
      {state.error ? (
        <View style={styles.feedback} accessibilityLiveRegion="polite">
          <Text accessibilityRole="alert" style={[styles.value, styles.errorText]}>{state.error.message}</Text>
          {state.error.value ? <Text selectable style={[styles.value, styles.errorText]}>{state.error.value}</Text> : null}
        </View>
      ) : null}
    </View>
  );
}

const styles = StyleSheet.create({
  card: { backgroundColor: colors.surface, padding: spacing.xl, borderRadius: radii.card,
    gap: spacing.lg, borderTopWidth: 4, borderTopColor: colors.primary },
  eyebrow: { ...typography.eyebrow, color: colors.secondaryText },
  name: { ...typography.pharmacyName, color: colors.text, flexShrink: 1 },
  distanceBlock: { borderBottomWidth: 1, borderBottomColor: colors.border, paddingBottom: spacing.lg, gap: spacing.xs },
  distance: { ...typography.distance, color: colors.primary, flexShrink: 1 },
  caption: { ...typography.small, color: colors.secondaryText },
  details: { gap: spacing.sm },
  label: { ...typography.label, color: colors.secondaryText, marginTop: spacing.xs },
  value: { ...typography.body, color: colors.text, flexShrink: 1 },
  actions: { flexDirection: 'row', flexWrap: 'wrap', gap: spacing.md },
  button: { flexGrow: 1, flexShrink: 1, flexBasis: 120, minWidth: 120, minHeight: 52,
    padding: spacing.lg, borderRadius: radii.control, alignItems: 'center', justifyContent: 'center',
    backgroundColor: colors.primary, borderWidth: 1, borderColor: colors.primary },
  buttonPressed: { backgroundColor: colors.primaryPressed },
  buttonText: { ...typography.action, color: colors.surface, textAlign: 'center', flexShrink: 1, maxWidth: '100%' },
  secondaryButton: { backgroundColor: colors.surface },
  secondaryPressed: { backgroundColor: colors.primarySoft },
  secondaryText: { ...typography.action, color: colors.primary, textAlign: 'center', flexShrink: 1, maxWidth: '100%' },
  buttonDisabled: { backgroundColor: colors.disabledBackground, borderColor: colors.disabledText },
  disabledText: { color: colors.disabledText },
  warning: { ...typography.caption, color: '#9a6400', backgroundColor: '#fff6e0', padding: spacing.md, borderRadius: radii.control },
  feedback: { padding: spacing.lg, borderRadius: radii.control, backgroundColor: colors.errorSurface, gap: spacing.sm },
  errorText: { color: colors.error },
});
