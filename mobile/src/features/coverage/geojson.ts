import type { LatLng } from 'react-native-maps';
import type { CoverageGeometry } from '../../api/types';

export type PolygonShape = { coordinates: LatLng[]; holes: LatLng[][] };

// GeoJSON stores points as [longitude, latitude]; react-native-maps wants {latitude, longitude}.
const toLatLng = ([lon, lat]: number[]): LatLng => ({ latitude: lat, longitude: lon });

/**
 * GeoJSON Polygon / MultiPolygon -> a list of shapes for <Polygon>.
 * In GeoJSON a polygon is a list of rings: the first is the outline, the others are holes
 * (e.g. an amber island surrounded by green).
 */
export function geometryToPolygons(geometry: CoverageGeometry | null): PolygonShape[] {
  if (!geometry) return [];
  const polygons = geometry.type === 'Polygon' ? [geometry.coordinates] : geometry.coordinates;
  return polygons.map(([outline, ...holes]) => ({
    coordinates: outline.map(toLatLng),
    holes: holes.map((ring) => ring.map(toLatLng)),
  }));
}
