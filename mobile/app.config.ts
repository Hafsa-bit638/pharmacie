import type { ExpoConfig } from 'expo/config';

const config: ExpoConfig = {
  name: 'Night Pharmacy Finder',
  slug: 'night-pharmacy-finder',
  version: '0.1.0',
  scheme: 'night-pharmacy-finder',
  orientation: 'portrait',
  platforms: ['android', 'ios'],
  android: {
    blockedPermissions: [
      'android.permission.ACCESS_BACKGROUND_LOCATION',
      'android.permission.FOREGROUND_SERVICE',
      'android.permission.FOREGROUND_SERVICE_LOCATION',
      'android.permission.ACTIVITY_RECOGNITION',
      'com.google.android.gms.permission.ACTIVITY_RECOGNITION',
    ],
  },
  plugins: [
    'expo-router',
    ['expo-location', {
      locationWhenInUsePermission: 'Autorisez Night Pharmacy Finder à utiliser votre position pendant cette recherche.',
      locationAlwaysPermission: false,
      locationAlwaysAndWhenInUsePermission: false,
      motionUsagePermission: false,
      locationFullAccuracyPermission: false,
      isIosBackgroundLocationEnabled: false,
      isAndroidBackgroundLocationEnabled: false,
      isAndroidForegroundServiceEnabled: false,
      isAndroidMotionActivityEnabled: false,
    }],
  ],
};

export default config;
