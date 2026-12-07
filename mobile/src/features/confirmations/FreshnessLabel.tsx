import { StyleSheet, Text, View } from 'react-native';

import type { ConfirmationStatus } from '../../api/types';
import { colors, spacing, typography } from '../../theme';

type Props = { status: ConfirmationStatus | null; minutesAgo: number | null };
const FRESH_MINUTES = 30;

export function FreshnessLabel({ status, minutesAgo }: Props) {
  const confirmed = status !== null && minutesAgo !== null;
  const fresh = confirmed && minutesAgo < FRESH_MINUTES;
  const marker = !confirmed ? colors.secondaryText : fresh ? '#207a45' : '#9a6400';
  const text = !confirmed
    ? 'Aucune confirmation récente · appelez avant de vous déplacer'
    : `Confirmée ${status === 'open' ? 'ouverte' : 'fermée'} ${minutesAgo < 1 ? 'à l’instant' : `il y a ${minutesAgo} min`}`;

  return (
    <View style={styles.row}>
      <View style={[styles.dot, { backgroundColor: marker }]} />
      <Text style={[styles.text, { color: marker }]}>{text}</Text>
    </View>
  );
}

const styles = StyleSheet.create({
  row: { flexDirection: 'row', alignItems: 'center', gap: spacing.sm },
  dot: { width: 8, height: 8, borderRadius: 4 },
  text: { ...typography.caption, flexShrink: 1 },
});
