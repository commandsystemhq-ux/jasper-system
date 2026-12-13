import { BrowserRouter, Routes, Route } from 'react-router-dom';
import { Layout } from './components/Layout';
import { CommandCenter } from './pages/CommandCenter';
import { CommandModule } from './pages/CommandModule';
import { WorkshopModule } from './pages/WorkshopModule';
import { VoiceModule } from './pages/VoiceModule';
import { SecurityModule } from './pages/SecurityModule';
import { MemoryModule } from './pages/MemoryModule';
import { TrainingModule } from './pages/TrainingModule';
import { AnalyticsModule } from './pages/AnalyticsModule';
import { ConfigModule } from './pages/ConfigModule';

function App() {
  return (
    <BrowserRouter>
      <Routes>
        <Route element={<Layout />}>
          <Route path="/" element={<CommandCenter />} />
          <Route path="/command" element={<CommandModule />} />
          <Route path="/workshop" element={<WorkshopModule />} />
          <Route path="/voice" element={<VoiceModule />} />
          <Route path="/security" element={<SecurityModule />} />
          <Route path="/memory" element={<MemoryModule />} />
          <Route path="/training" element={<TrainingModule />} />
          <Route path="/analytics" element={<AnalyticsModule />} />
          <Route path="/config" element={<ConfigModule />} />
        </Route>
      </Routes>
    </BrowserRouter>
  );
}

export default App;
