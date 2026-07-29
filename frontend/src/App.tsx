import { Link, Route, Routes } from "react-router-dom";
import IncidentList from "./pages/IncidentList";
import IncidentDetail from "./pages/IncidentDetail";
import SubmitIncident from "./pages/SubmitIncident";
import Analytics from "./pages/Analytics";

export default function App() {
  return (
    <div className="app">
      <header className="app-header">
        <Link to="/" className="brand">
          Incident Diagnosis Agent
        </Link>
        <nav>
          <Link to="/">Incidents</Link>
          <Link to="/analytics">Analytics</Link>
          <Link to="/submit" className="btn btn-primary">
            + Submit
          </Link>
        </nav>
      </header>

      <main className="app-main">
        <Routes>
          <Route path="/" element={<IncidentList />} />
          <Route path="/analytics" element={<Analytics />} />
          <Route path="/submit" element={<SubmitIncident />} />
          <Route path="/incidents/:id" element={<IncidentDetail />} />
        </Routes>
      </main>

      <footer className="app-footer">
        Diagnoses &amp; suggests — never auto-applies fixes.
      </footer>
    </div>
  );
}
