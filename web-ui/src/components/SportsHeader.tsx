import { Link, useLocation } from "react-router-dom";

interface SportsHeaderProps {
  updatedLabel: string;
  season: number | null;
  week: number | null;
}

function SportsHeader({ updatedLabel, season, week }: SportsHeaderProps) {
  const { pathname } = useLocation();

  return (
    <header className="sports-header">
      <div className="sports-header-inner">
        <Link to="/" className="sports-wordmark" aria-label="NFL Sideline — home">
          <span className="mark" aria-hidden="true" />
          NFL Sideline
        </Link>

        <nav className="sports-nav" aria-label="Primary">
          <Link to="/" className={`sports-nav-item ${pathname === "/" ? "active" : ""}`}>
            Games
          </Link>
          <Link to="/models" className={`sports-nav-item ${pathname.startsWith("/models") ? "active" : ""}`}>
            Models
          </Link>
          <span className="sports-nav-item inert">Analysis</span>
          <span className="sports-nav-item inert">Markets</span>
          {week !== null && <span className="sports-nav-item inert">Week {String(week).padStart(2, "0")}</span>}
        </nav>

        <div className="sports-meta">
          {season !== null && <span className="season">{season}</span>}
          {week !== null && <span className="week">Week {String(week).padStart(2, "0")}</span>}
          <span className={`updated ${updatedLabel.startsWith("Updated —") ? "" : "online"}`}>
            {updatedLabel}
          </span>
        </div>
      </div>
    </header>
  );
}

export default SportsHeader;
