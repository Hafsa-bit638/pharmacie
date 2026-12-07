/** Formats HTTP communs, alignés sur docs/api-contract.md. */
export type HealthResponse = { status: 'ok' };

export type Position = Readonly<{ latitude: number; longitude: number }>;

export type DrivingRoute = {
  status: 'ok';
  profile: 'driving';
  distance_m: number;
  duration_s: number;
  geometry: { type: 'LineString'; coordinates: [number, number][] };
};
export type RouteResponse = DrivingRoute | {
  status: 'no_route'; profile: 'driving'; distance_m: null; duration_s: null; geometry: null;
};

export type NearestPharmacy = {
  id: number;
  name: string;
  address: string;
  phone: string | null;
  latitude: number;
  longitude: number;
  distance_m: number;
  has_active_24h_duty: boolean;
  last_status: 'open' | 'closed' | null;
  last_confirmed_at: string | null;
  /** Age of the last report in whole minutes, computed by the database clock. */
  minutes_ago: number | null;
  /** "Closed" votes still below the quorum: the pharmacy is listed, but be careful. */
  closed_reports: number;
};

export type ConfirmationStatus = 'open' | 'closed';

export type ConfirmationResult = {
  event_id: string;
  status: ConfirmationStatus;
  /** True when the server checked that the reporter was near the pharmacy. */
  verified: boolean;
  distance_m: number | null;
};

export type OpenPharmacy = {
  id: number;
  name: string;
  address: string;
  phone: string | null;
  last_status: ConfirmationStatus | null;
  minutes_ago: number | null;
};

export type RecentConfirmation = {
  id: number;
  name: string;
  status: ConfirmationStatus;
  minutes_ago: number;
};

export type CoverageGeometry =
  | { type: 'Polygon'; coordinates: number[][][] }
  | { type: 'MultiPolygon'; coordinates: number[][][][] };

export type CoverageResponse = {
  radius_m: number;
  open_count: number;
  covered_pct: number;
  uncovered_pct: number;
  covered: CoverageGeometry | null;
  uncovered: CoverageGeometry | null;
  open_pharmacies: { id: number; name: string; lat: number; lon: number }[];
};

export type DistrictCoverage = {
  id: number;
  name: string;
  area_km2: number;
  covered_pct: number;
  open_pharmacies: number;
  total_pharmacies: number;
};

export type DistrictCoverageResponse = {
  radius_m: number;
  /** True while the zones are the approximate demo ones, not the official limits. */
  approximate: boolean;
  districts: DistrictCoverage[];
};

export type Reinforcement = {
  rank: number;
  id: number;
  name: string;
  address: string;
  district: string | null;
  lat: number;
  lon: number;
  gain_pct: number;
  covered_pct_after: number;
};

export type ReinforcementResponse = {
  radius_m: number;
  current_covered_pct: number;
  final_covered_pct: number;
  recommendations: Reinforcement[];
};
