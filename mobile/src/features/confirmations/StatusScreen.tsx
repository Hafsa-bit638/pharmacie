import { useEffect, useRef, useState } from 'react';
import { FlatList, Pressable, RefreshControl, StyleSheet, Text, View } from 'react-native';

import { getOpenNow, getRecentConfirmations } from '../../api/client';
import type { ConfirmationStatus as StatusType, OpenPharmacy, RecentConfirmation } from '../../api/types';
import { colors, radii, spacing, typography } from '../../theme';
import { usePolling } from '../../hooks/usePolling';
import { ConfirmationPanel } from './ConfirmationPanel';
import { ErrorBanner } from './ErrorBanner';
import { FreshnessLabel } from './FreshnessLabel';

const REFRESH_MS = 5000;
const loadStatus = () => Promise.all([getOpenNow(), getRecentConfirmations(8)]);

export function StatusScreen() {
  const { data, error, refresh } = usePolling(loadStatus, REFRESH_MS);
  const [refreshing, setRefreshing] = useState(false);
  const [notice, setNotice] = useState<string | null>(null);
  const noticeTimer = useRef<ReturnType<typeof setTimeout> | null>(null);
  const refreshTimer = useRef<ReturnType<typeof setTimeout> | null>(null);
  const [pharmacies, reports]: [OpenPharmacy[], RecentConfirmation[]] = data ?? [[], []];

  useEffect(() => () => {
    if (noticeTimer.current) clearTimeout(noticeTimer.current);
    if (refreshTimer.current) clearTimeout(refreshTimer.current);
  }, []);

  function reportSent(pharmacy: OpenPharmacy, status: StatusType) {
    setNotice(`Merci : votre signalement « ${status === 'open' ? 'ouverte' : 'fermée'} » pour ${pharmacy.name} a été transmis.`);
    if (noticeTimer.current) clearTimeout(noticeTimer.current);
    if (refreshTimer.current) clearTimeout(refreshTimer.current);
    noticeTimer.current = setTimeout(() => setNotice(null), 5000);
    refreshTimer.current = setTimeout(() => { void refresh(); }, 800);
  }

  async function onRefresh() {
    setRefreshing(true);
    await refresh();
    setRefreshing(false);
  }

  return (
    <View style={styles.screen}>
      <View style={styles.header}>
        <Text accessibilityRole="header" style={styles.title}>Pharmacies ouvertes</Text>
        <Text style={styles.subtitle}>{pharmacies.length} pharmacie{pharmacies.length === 1 ? '' : 's'} actuellement ouverte{pharmacies.length === 1 ? '' : 's'}</Text>
      </View>
      {error ? <ErrorBanner message={error} /> : null}
      {notice ? <Text accessibilityLiveRegion="polite" style={styles.notice}>{notice}</Text> : null}
      <FlatList
        data={pharmacies}
        keyExtractor={(item) => String(item.id)}
        contentContainerStyle={styles.list}
        refreshControl={<RefreshControl refreshing={refreshing} onRefresh={() => { void onRefresh(); }} />}
        ListEmptyComponent={data ? <Text style={styles.empty}>Aucune pharmacie ouverte actuellement.</Text> : undefined}
        renderItem={({ item }) => (
          <View style={styles.card}>
            <Text style={styles.name}>{item.name}</Text>
            <Text style={styles.address}>{item.address}</Text>
            <View style={styles.freshness}>
              <FreshnessLabel status={item.last_status} minutesAgo={item.minutes_ago} />
            </View>
            <ConfirmationPanel pharmacyId={item.id} />
          </View>
        )}
        ListFooterComponent={
          <View style={styles.reports}>
            <Text accessibilityRole="header" style={styles.sectionTitle}>Derniers signalements</Text>
            {data && reports.length === 0 ? <Text style={styles.empty}>Aucun signalement récent.</Text> : null}
            {reports.map((report, index) => (
              // report.id is the PHARMACY id: the same pharmacy can have several reports.
              <View key={`${report.id}-${index}`} style={styles.reportRow}>
                <View style={[styles.dot, { backgroundColor: report.status === 'open' ? '#207a45' : '#a8322a' }]} />
                <Text style={styles.reportText}>
                  <Text style={styles.reportName}>{report.name}</Text>
                  {` · signalée ${report.status === 'open' ? 'ouverte' : 'fermée'} ${report.minutes_ago < 1 ? 'à l’instant' : `il y a ${report.minutes_ago} min`}`}
                </Text>
              </View>
            ))}
          </View>
        }
      />
    </View>
  );
}

const styles = StyleSheet.create({
  screen: { flex: 1, backgroundColor: colors.background },
  header: { paddingHorizontal: spacing.xl, paddingTop: spacing.lg, paddingBottom: spacing.sm, gap: spacing.xs },
  title: { ...typography.heading, color: colors.text },
  subtitle: { ...typography.caption, color: colors.secondaryText },
  notice: { ...typography.caption, color: colors.primary, backgroundColor: colors.primarySoft, padding: spacing.md },
  list: { padding: spacing.lg, gap: spacing.md, paddingBottom: spacing.section },
  card: { backgroundColor: colors.surface, borderRadius: radii.card, padding: spacing.lg,
    borderWidth: 1, borderColor: colors.border, gap: spacing.md },
  name: { ...typography.section, color: colors.text },
  address: { ...typography.caption, color: colors.secondaryText },
  freshness: { paddingVertical: spacing.xs },
  empty: { ...typography.body, color: colors.secondaryText, textAlign: 'center', paddingVertical: spacing.lg },
  reports: { gap: spacing.md, marginTop: spacing.lg },
  sectionTitle: { ...typography.section, color: colors.text },
  reportRow: { flexDirection: 'row', alignItems: 'center', gap: spacing.sm },
  dot: { width: 8, height: 8, borderRadius: 4 },
  reportText: { ...typography.caption, color: colors.secondaryText, flex: 1 },
  reportName: { color: colors.text, fontWeight: '600' },
});
