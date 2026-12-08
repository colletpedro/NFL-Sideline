import { lazy, Suspense } from "react";
import { BrowserRouter, Routes, Route } from "react-router-dom";
import Layout from "./components/Layout";
import Home from "./pages/Home";
import MatchupDashboard from "./pages/MatchupDashboard";
const ModelsOverview = lazy(() => import("./features/model-hub/pages").then((m) => ({ default: m.ModelsOverview })));
const ModelDetailPage = lazy(() => import("./features/model-hub/pages").then((m) => ({ default: m.ModelDetailPage })));
const ModelLabAbout = lazy(() => import("./features/model-hub/about").then((m) => ({ default: m.ModelLabAbout })));
const modelsFallback = <div className="page-state" role="status">Loading models…</div>;

function App() {
  return (
    <BrowserRouter>
      <Layout>
        <Routes>
          <Route path="/" element={<Home />} />
          <Route path="/game/:id" element={<MatchupDashboard />} />
          <Route path="/models" element={<Suspense fallback={modelsFallback}><ModelsOverview /></Suspense>} />
          <Route path="/models/about" element={<Suspense fallback={modelsFallback}><ModelLabAbout /></Suspense>} />
          <Route path="/models/:key" element={<Suspense fallback={modelsFallback}><ModelDetailPage /></Suspense>} />
        </Routes>
      </Layout>
    </BrowserRouter>
  );
}

export default App;