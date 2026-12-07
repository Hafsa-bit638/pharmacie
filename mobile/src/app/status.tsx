import { SafeAreaView } from 'react-native-safe-area-context';

import { StatusScreen } from '../features/confirmations/StatusScreen';

export default function PharmacyStatusRoute() {
  return (
    <SafeAreaView style={{ flex: 1 }} edges={['bottom', 'left', 'right']}>
      <StatusScreen />
    </SafeAreaView>
  );
}
