import { Component, useEffect, useMemo, useState, useSyncExternalStore, type ReactNode } from 'react';
import { ActivityIndicator, Platform, Pressable, StyleSheet, Text, View } from 'react-native';

import type { Position } from '../api/types';
import { createMapLoadController, getMapGeometry, getPositionMarker } from './mapGeometry';
import { colors, radii, spacing, typography } from '../theme';

type Props = {
  origin: Position | null;
  pharmacy: Position | null;
  pharmacyName: string;
  source: 'current' | 'demo';
  routeCoordinates?: readonly Position[];
};
type Maps = typeof import('react-native-maps');

class MapBoundary extends Component<{ children: ReactNode; onFailure(): void }, { failed: boolean }> {
  state = { failed: false };
  static getDerivedStateFromError() { return { failed: true }; }
  componentDidCatch() { this.props.onFailure(); } // No raw error, coordinate or stack logging.
  render() { return this.state.failed ? null : this.props.children; }
}

/** Shared, non-interactive preview. Knows neither nearest sessions nor confirmations. */
export function PharmacyMap({ origin, pharmacy, pharmacyName, source, routeCoordinates }: Props) {
  const [width, setWidth] = useState(320);
  const geometry = getMapGeometry(origin, pharmacy, width, 240, routeCoordinates);
  const controller = useMemo(() => createMapLoadController(),
    [origin?.latitude, origin?.longitude, pharmacy?.latitude, pharmacy?.longitude, source, pharmacyName, routeCoordinates]);
  const state = useSyncExternalStore(controller.subscribe, controller.getSnapshot, controller.getSnapshot);
  const [native, setNative] = useState<{ maps: Maps; attempt: number; controller: typeof controller } | null>(null);

  useEffect(() => {
    if (geometry.ok) controller.retry();
    return () => controller.stop();
  }, [controller, geometry.ok]);
  useEffect(() => {
    if (state.attempt === 0 || !geometry.ok) return;
    let active = true;
    void import('react-native-maps').then(maps => {
      if (active && controller.accepts(state.attempt)) setNative({ maps, attempt: state.attempt, controller });
    }).catch(() => { if (active) controller.fail(state.attempt); });
    return () => { active = false; };
  }, [controller, state.attempt, geometry.ok]);

  const module = native?.controller === controller && native.attempt === state.attempt ? native.maps : null;
  const fallback = !geometry.ok || state.status === 'error';
  const { title: userLabel, color: userColor } = getPositionMarker(source);

  return (
    <View style={styles.card}>
      <Text accessibilityRole="header" style={styles.title}>{routeCoordinates ? 'Carte · trajet en voiture' : 'Carte · à vol d’oiseau'}</Text>
      <Text style={[styles.legend, { color: userColor }]}>{userLabel}</Text>
      <Text style={styles.legend}>Pharmacie : {pharmacyName}</Text>
      {fallback ? (
        <Text accessibilityRole="alert" style={[styles.body, styles.errorText]}>
          {!geometry.ok ? geometry.message : 'La carte n’a pas pu être chargée. La fiche et ses boutons restent disponibles.'}
        </Text>
      ) : (
        <View style={styles.frame} pointerEvents="none"
          onLayout={event => setWidth(event.nativeEvent.layout.width)}>
          {module ? (
            <MapBoundary key={state.attempt} onFailure={() => controller.fail(state.attempt)}>
              <module.default style={StyleSheet.absoluteFill} region={geometry.region}
                scrollEnabled={false} zoomEnabled={false} zoomTapEnabled={false}
                rotateEnabled={false} pitchEnabled={false} toolbarEnabled={false}
                showsUserLocation={false} showsMyLocationButton={false}
                onMapLoaded={() => controller.loaded(state.attempt)}
                onMapReady={() => { if (Platform.OS === 'ios') controller.loaded(state.attempt); }}>
                <module.Marker coordinate={geometry.origin} title={userLabel} pinColor={userColor} />
                <module.Marker coordinate={geometry.pharmacy} title={pharmacyName} pinColor={colors.primary} />
                <module.Polyline coordinates={geometry.line}
                  strokeColor={colors.surface} strokeWidth={7} geodesic={!routeCoordinates} />
                <module.Polyline coordinates={geometry.line}
                  strokeColor={colors.primary} strokeWidth={4} geodesic={!routeCoordinates} />
              </module.default>
            </MapBoundary>
          ) : null}
          {state.status === 'loading' ? (
            <View style={styles.loading} accessibilityLiveRegion="polite">
              <ActivityIndicator color={colors.primary} />
              <Text style={styles.body}>Chargement de la carte…</Text>
            </View>
          ) : null}
        </View>
      )}
      {geometry.ok ? (
        <Pressable accessibilityRole="button" onPress={controller.retry}
          style={({ pressed }) => [styles.button, pressed && styles.pressed]}>
          <Text style={styles.buttonText}>Réessayer la carte</Text>
        </Pressable>
      ) : null}
      {!fallback && state.status === 'ready' ? (
        <Text style={styles.caption}>Si le fond reste vide, utilisez « Réessayer la carte ». La fiche reste disponible.</Text>
      ) : null}
      <Text style={styles.caption}>{routeCoordinates ? 'Tracé routier. Aperçu non interactif.' : 'Liaison directe, sans itinéraire routier. Aperçu non interactif.'}</Text>
    </View>
  );
}

const styles = StyleSheet.create({
  card: { backgroundColor: colors.surface, padding: spacing.xl, borderRadius: radii.card, gap: spacing.md },
  title: { ...typography.section, color: colors.text },
  legend: { ...typography.label, color: colors.primary },
  body: { ...typography.small, color: colors.secondaryText },
  errorText: { color: colors.error },
  caption: { ...typography.caption, color: colors.secondaryText },
  frame: { height: 240, overflow: 'hidden', borderRadius: radii.control, backgroundColor: colors.mapBackground },
  loading: { position: 'absolute', top: 0, right: 0, bottom: 0, left: 0,
    alignItems: 'center', justifyContent: 'center', gap: spacing.md, padding: spacing.md,
    backgroundColor: colors.mapBackground },
  button: { minHeight: 52, borderWidth: 1, borderColor: colors.primary, borderRadius: radii.control, padding: spacing.lg,
    alignItems: 'center', justifyContent: 'center', backgroundColor: colors.surface },
  buttonText: { ...typography.action, color: colors.primary, textAlign: 'center', maxWidth: '100%', flexShrink: 1 },
  pressed: { backgroundColor: colors.primarySoft },
});
