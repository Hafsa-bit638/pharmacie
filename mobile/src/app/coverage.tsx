import { SafeAreaView } from 'react-native-safe-area-context';

import { CoverageScreen } from '../features/coverage/CoverageScreen';

export default function CoverageRoute() {
  return (
    <SafeAreaView style={{ flex: 1 }} edges={['bottom', 'left', 'right']}>
      <CoverageScreen />
    </SafeAreaView>
  );
}
