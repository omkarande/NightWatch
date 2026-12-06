import { NavLink, Route, Routes } from "react-router-dom";
import { Incident } from "./Incident.jsx";
import { Scorecard } from "./Scorecard.jsx";

export function App() {
  return (
    <div className="app">
      <header className="top">
        <div>
          <p className="brand">Nightwatch</p>
          <p className="brand-sub">Mintlane on-call</p>
        </div>
        <nav>
          <NavLink to="/" end>
            Incident
          </NavLink>
          <NavLink to="/scorecard">Scorecard</NavLink>
        </nav>
      </header>
      <Routes>
        <Route path="/" element={<Incident />} />
        <Route path="/incidents/:incidentId" element={<Incident />} />
        <Route path="/scorecard" element={<Scorecard />} />
      </Routes>
    </div>
  );
}
