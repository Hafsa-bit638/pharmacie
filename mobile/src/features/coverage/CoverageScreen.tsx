import { useEffect, useMemo, useRef } from 'react';
import { ScrollView, StyleSheet, Text, View } from 'react-native';
import MapView, { Marker, Polygon } from 'react-native-maps';

import { getCoverage, getDistrictCoverage, getReinforcements } from '../../api/client';
import { colors, radii, spacing, typography } from '../../theme';
import { usePolling } from '../../hooks/usePolling';
import { ErrorBanner } from '../confirmations/ErrorBanner';
import { formatGain, formatPercent } from './format';
import { geometryToPolygons } from './geojson';

const REFRESH_MS = 5000;
// The two analyses below are heavier and change slowly: poll them less often.
const ANALYSIS_REFRESH_MS = 30000;
const COVERAGE_RADIUS_KM = 3;
const REINFORCEMENT_COUNT = 3;
const CASABLANCA = { latitude: 33.57, longitude: -7.6, latitudeDelta: 0.3, longitudeDelta: 0.3 };
const coveredColor = '#207a45';
const uncoveredColor = '#bd7900';
const reinforceColor = '#1f5fbf';
const loadCoverage = () => getCoverage(COVERAGE_RADIUS_KM);
const loadDistricts = () => getDistrictCoverage(COVERAGE_RADIUS_KM);
const loadReinforcements = () => getReinforcements(COVERAGE_RADIUS_KM, REINFORCEMENT_COUNT);

function barColor(percent: number): string {
  return percent >= 80 ? coveredColor : percent >= 40 ? '#9a6400' : '#a8322a';
}

export function CoverageScreen() {
  const { data: coverage, error } = usePolling(loadCoverage, REFRESH_MS);
  const { data: districts } = usePolling(loadDistricts, ANALYSIS_REFRESH_MS);
  const { data: reinforcement } = usePolling(loadReinforcements, ANALYSIS_REFRESH_MS);
  const mapRef = useRef<MapView>(null);
  const fitted = useRef(false);

  const covered = useMemo(() => geometryToPolygons(coverage?.covered ?? null), [coverage]);
  const uncovered = useMemo(() => geometryToPolygons(coverage?.uncovered ?? null), [coverage]);

  useEffect(() => {
    if (fitted.current || (covered.length === 0 && uncovered.length === 0)) return;
    const points = [...covered, ...uncovered].flatMap((shape) => shape.coordinates);
    mapRef.current?.fitToCoordinates(points, {
      edgePadding: { top: 40, right: 40, bottom: 200, left: 40 },
      animated: false,
    });
    fitted.current = true;
  }, [covered, uncovered]);

  return (
    <View style={styles.screen}>
      {error ? <ErrorBanner message={error} /> : null}
      <View style={styles.mapArea}>
        <MapView ref={mapRef} style={styles.map} initialRegion={CASABLANCA}>
          {uncovered.map((shape, index) => (
            <Polygon key={`uncovered-${index}`} coordinates={shape.coordinates} holes={shape.holes}
              fillColor="rgba(189, 121, 0, 0.22)" strokeColor={uncoveredColor} strokeWidth={1} />
          ))}
          {covered.map((shape, index) => (
            <Polygon key={`covered-${index}`} coordinates={shape.coordinates} holes={shape.holes}
              fillColor="rgba(32, 122, 69, 0.22)" strokeColor={coveredColor} strokeWidth={1} />
          ))}
          {coverage?.open_pharmacies.map((pharmacy) => (
            <Marker key={pharmacy.id} coordinate={{ latitude: pharmacy.lat, longitude: pharmacy.lon }}
              title={pharmacy.name} pinColor={coveredColor} />
          ))}
          {reinforcement?.recommendations.map((item) => (
            <Marker key={`reinforce-${item.id}`} coordinate={{ latitude: item.lat, longitude: item.lon }}
              title={`À renforcer n°${item.rank} : ${item.name}`} pinColor={reinforceColor} />
          ))}
        </MapView>

        <View style={styles.card}>
          <Text style={styles.eyebrow}>COUVERTURE DE GARDE</Text>
          {coverage ? (
            <>
              <Text style={styles.sentence}>
                {coverage.uncovered_pct}% de la zone est à plus de {COVERAGE_RADIUS_KM} km d’une pharmacie ouverte.
              </Text>
              <Text style={styles.count}>
                {coverage.open_count} pharmacie{coverage.open_count === 1 ? '' : 's'} ouverte{coverage.open_count === 1 ? '' : 's'}
              </Text>
            </>
          ) : <Text style={styles.count}>Chargement de la couverture…</Text>}
          <View style={styles.legendRow}>
            <View style={[styles.swatch, { backgroundColor: coveredColor }]} />
            <Text style={styles.legend}>À moins de {COVERAGE_RADIUS_KM} km d’une pharmacie ouverte</Text>
          </View>
          <View style={styles.legendRow}>
            <View style={[styles.swatch, { backgroundColor: uncoveredColor }]} />
            <Text style={styles.legend}>Aucune pharmacie ouverte à moins de {COVERAGE_RADIUS_KM} km</Text>
          </View>
          {reinforcement && reinforcement.recommendations.length > 0 ? (
            <View style={styles.legendRow}>
              <View style={[styles.swatch, { backgroundColor: reinforceColor }]} />
              <Text style={styles.legend}>Pharmacie à mettre de garde en priorité</Text>
            </View>
          ) : null}
        </View>
      </View>

      <ScrollView style={styles.analysis} contentContainerStyle={styles.analysisContent}>
        <Text accessibilityRole="header" style={styles.sectionTitle}>Zones à renforcer</Text>
        {!reinforcement ? <Text style={styles.muted}>Calcul des recommandations…</Text>
          : reinforcement.recommendations.length === 0
            ? <Text style={styles.muted}>Aucune pharmacie supplémentaire n’améliorerait la couverture ce soir.</Text>
            : (
              <>
                <Text style={styles.muted}>
                  Pharmacies à mettre de garde en priorité pour couvrir le plus de zones aujourd’hui non couvertes.
                </Text>
                {reinforcement.recommendations.map((item) => (
                  <View key={item.id} style={styles.recoRow}>
                    <Text style={styles.recoRank}>{item.rank}</Text>
                    <View style={styles.recoBody}>
                      <Text style={styles.recoName}>{item.name}</Text>
                      <Text style={styles.muted}>
                        {item.district ? `${item.district} · ` : ''}{formatGain(item.gain_pct)} · couverture {formatPercent(item.covered_pct_after)}
                      </Text>
                    </View>
                  </View>
                ))}
                <Text style={styles.muted}>
                  Avec ces {reinforcement.recommendations.length} gardes, la couverture passerait de{' '}
                  {formatPercent(reinforcement.current_covered_pct)} à {formatPercent(reinforcement.final_covered_pct)}.
                </Text>
              </>
            )}

        <Text accessibilityRole="header" style={[styles.sectionTitle, styles.sectionGap]}>Couverture par arrondissement</Text>
        {!districts ? <Text style={styles.muted}>Chargement des arrondissements…</Text>
          : districts.districts.length === 0
            ? <Text style={styles.muted}>Aucun arrondissement disponible.</Text>
            : districts.districts.map((district) => (
              <View key={district.id} style={styles.districtRow}>
                <View style={styles.districtHead}>
                  <Text style={styles.districtName}>{district.name}</Text>
                  <Text style={[styles.districtPercent, { color: barColor(district.covered_pct) }]}>
                    {formatPercent(district.covered_pct)}
                  </Text>
                </View>
                <View style={styles.track}>
                  <View style={[styles.fill, { width: `${district.covered_pct}%`, backgroundColor: barColor(district.covered_pct) }]} />
                </View>
                <Text style={styles.muted}>
                  {district.open_pharmacies} ouverte{district.open_pharmacies === 1 ? '' : 's'} sur {district.total_pharmacies} pharmacie{district.total_pharmacies === 1 ? '' : 's'}
                </Text>
              </View>
            ))}
        {districts?.approximate ? (
          <Text style={styles.muted}>Limites d’arrondissements approximatives (démonstration), pas les limites officielles.</Text>
        ) : null}
      </ScrollView>
    </View>
  );
}

const styles = StyleSheet.create({
  screen: { flex: 1, backgroundColor: colors.background },
  mapArea: { flex: 1, minHeight: 260 },
  map: { flex: 1 },
  card: { position: 'absolute', left: spacing.md, right: spacing.md, bottom: spacing.md,
    backgroundColor: colors.surface, borderRadius: radii.card, padding: spacing.lg,
    borderWidth: 1, borderColor: colors.border, gap: spacing.xs },
  eyebrow: { ...typography.eyebrow, color: colors.secondaryText },
  sentence: { ...typography.action, color: colors.text },
  count: { ...typography.caption, color: colors.secondaryText, marginBottom: spacing.xs },
  legendRow: { flexDirection: 'row', alignItems: 'center', gap: spacing.sm },
  swatch: { width: 12, height: 12, borderRadius: 3 },
  legend: { ...typography.small, color: colors.text, flex: 1 },
  analysis: { maxHeight: 300, backgroundColor: colors.surface, borderTopWidth: 1, borderTopColor: colors.border },
  analysisContent: { padding: spacing.lg, gap: spacing.md },
  sectionTitle: { ...typography.section, color: colors.text },
  sectionGap: { marginTop: spacing.lg },
  muted: { ...typography.caption, color: colors.secondaryText },
  recoRow: { flexDirection: 'row', gap: spacing.md, alignItems: 'center' },
  recoRank: { ...typography.action, color: colors.surface, backgroundColor: reinforceColor,
    width: 28, height: 28, borderRadius: 14, textAlign: 'center', lineHeight: 28, overflow: 'hidden' },
  recoBody: { flex: 1, gap: 2 },
  recoName: { ...typography.label, color: colors.text },
  districtRow: { gap: spacing.xs },
  districtHead: { flexDirection: 'row', justifyContent: 'space-between', gap: spacing.md },
  districtName: { ...typography.label, color: colors.text, flexShrink: 1 },
  districtPercent: { ...typography.label },
  track: { height: 8, borderRadius: 4, backgroundColor: colors.border, overflow: 'hidden' },
  fill: { height: 8, borderRadius: 4 },
});
