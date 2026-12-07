import { StyleSheet, Text } from 'react-native';

import { colors, spacing, typography } from '../../theme';

export function ErrorBanner({ message }: { message: string }) {
  return <Text accessibilityRole="alert" style={styles.banner}>{message}</Text>;
}

const styles = StyleSheet.create({
  banner: {
    backgroundColor: colors.errorSurface,
    color: colors.error,
    padding: spacing.md,
    ...typography.caption,
    textAlign: 'center',
  },
});
