import { useCallback, useRef } from 'react';
import { Link, useFocusEffect, useRouter } from 'expo-router';
import { ActivityIndicator, Pressable, ScrollView, StyleSheet, Text, View } from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';

import { useNearest } from '../features/nearest/useNearest';
import { LocationSummary } from '../features/nearest/LocationSummary';
import { colors, radii, spacing, typography } from '../theme';

export default function HomeScreen() {
  const router = useRouter();
  const { state, search, searchDemo } = useNearest();
  const navigating = useRef(false);
  const loading = state.status === 'loading' || state.status === 'locating' || state.settingsOpening;
  useFocusEffect(useCallback(() => { navigating.current = false; }, []));

  function findNearest(source: 'current' | 'demo') {
    if (navigating.current || loading) return;
    navigating.current = true;
    if (!(source === 'demo' ? searchDemo() : search())) {
      navigating.current = false;
      return;
    }
    // navigate reuses an existing result route; never force-push duplicate pages.
    router.navigate('/result');
  }

  return (
    <SafeAreaView style={styles.screen} edges={['bottom', 'left', 'right']}>
      <ScrollView contentContainerStyle={styles.content}>
        <Text style={styles.eyebrow}>UNE PHARMACIE OUVERTE</Text>
        <Text accessibilityRole="header" style={styles.title}>Trouvez la plus proche.</Text>
        <Text style={styles.description}>Recherchez une pharmacie ouverte autour de votre position actuelle.</Text>
        <LocationSummary location={null} />
        <Pressable
          accessibilityRole="button"
          accessibilityState={{ disabled: loading, busy: loading }}
          disabled={loading}
          onPress={() => findNearest('current')}
          style={({ pressed }) => [styles.button, pressed && styles.buttonPressed, loading && styles.buttonDisabled]}
        >
          {loading ? <ActivityIndicator color={colors.disabledText} /> : null}
          <Text style={[styles.buttonText, loading && styles.disabledText]}>{loading ? 'Recherche en cours…' : 'Trouver la pharmacie la plus proche'}</Text>
        </Pressable>
        <Pressable
          accessibilityRole="button"
          accessibilityState={{ disabled: loading }}
          disabled={loading}
          onPress={() => findNearest('demo')}
          style={({ pressed }) => [styles.secondaryButton, pressed && styles.secondaryPressed, loading && styles.buttonDisabled]}
        >
          <Text style={[styles.secondaryText, loading && styles.disabledText]}>Utiliser la position de démo</Text>
        </Pressable>
        <View style={styles.featureLinks}>
          <Link href="/status" asChild>
            <Pressable accessibilityRole="button" style={({ pressed }) => [styles.featureLink, pressed && styles.secondaryPressed]}>
              <Text style={styles.featureLinkText}>Voir les pharmacies ouvertes et signaler leur état</Text>
            </Pressable>
          </Link>
          <Link href="/coverage" asChild>
            <Pressable accessibilityRole="button" style={({ pressed }) => [styles.featureLink, pressed && styles.secondaryPressed]}>
              <Text style={styles.featureLinkText}>Afficher la carte de couverture</Text>
            </Pressable>
          </Link>
        </View>
        <Text style={styles.footnote}>Distances à vol d’oiseau · localisation uniquement à votre demande</Text>
      </ScrollView>
    </SafeAreaView>
  );
}

const styles = StyleSheet.create({
  screen: { flex: 1, backgroundColor: colors.background },
  content: { flexGrow: 1, justifyContent: 'flex-start', padding: spacing.xl, paddingTop: spacing.section,
    maxWidth: 560, width: '100%', alignSelf: 'center', gap: spacing.xl },
  eyebrow: { ...typography.eyebrow, color: colors.secondaryText },
  title: { ...typography.display, color: colors.text },
  description: { ...typography.body, color: colors.secondaryText },
  button: { minHeight: 56, borderRadius: radii.control, backgroundColor: colors.primary,
    alignItems: 'center', justifyContent: 'center', padding: spacing.lg, gap: spacing.sm },
  buttonPressed: { backgroundColor: colors.primaryPressed },
  buttonDisabled: { backgroundColor: colors.disabledBackground, borderColor: colors.disabledText },
  disabledText: { color: colors.disabledText },
  buttonText: { ...typography.action, color: colors.surface, textAlign: 'center', flexShrink: 1, maxWidth: '100%' },
  secondaryButton: { minHeight: 52, padding: spacing.lg, alignItems: 'center', justifyContent: 'center',
    borderRadius: radii.control, borderWidth: 1, borderColor: colors.primary, backgroundColor: colors.surface },
  secondaryPressed: { backgroundColor: colors.primarySoft },
  secondaryText: { ...typography.action, color: colors.primary, textAlign: 'center', flexShrink: 1, maxWidth: '100%' },
  featureLinks: { gap: spacing.sm },
  featureLink: { minHeight: 48, padding: spacing.md, borderRadius: radii.control,
    borderWidth: 1, borderColor: colors.border, backgroundColor: colors.surface, justifyContent: 'center' },
  featureLinkText: { ...typography.caption, color: colors.primary, textAlign: 'center' },
  footnote: { ...typography.caption, color: colors.secondaryText, textAlign: 'center' },
});
