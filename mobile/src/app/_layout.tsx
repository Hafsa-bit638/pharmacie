import { Stack } from 'expo-router';

import { SearchProvider } from '../features/nearest/SearchProvider';
import { colors, typography } from '../theme';

export default function RootLayout() {
  return (
    <SearchProvider>
      <Stack screenOptions={{ headerStyle: { backgroundColor: colors.surface }, headerTintColor: colors.text,
        headerTitleStyle: { fontSize: typography.action.fontSize, fontWeight: typography.action.fontWeight },
        contentStyle: { backgroundColor: colors.background } }}>
        <Stack.Screen name="index" options={{ title: 'Night Pharmacy Finder' }} />
        <Stack.Screen name="result" options={{ title: 'Votre résultat' }} />
        <Stack.Screen name="status" options={{ title: 'État des pharmacies' }} />
        <Stack.Screen name="coverage" options={{ title: 'Couverture de garde' }} />
      </Stack>
    </SearchProvider>
  );
}
