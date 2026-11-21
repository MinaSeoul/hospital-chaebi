import { StatusBar } from 'expo-status-bar';
import { DocumentCaptureScreen } from './src/features/documentCapture/DocumentCaptureScreen';

export default function App() {
  return (
    <>
      <DocumentCaptureScreen />
      <StatusBar style="auto" />
    </>
  );
}
