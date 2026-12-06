import { useState, type CSSProperties } from "react";
import { teamColor } from "../services/teamColors";
import { espnLogo } from "../services/teamLogos";

interface TeamMarkProps {
  abbr: string;
  className: string;
  /** Logo URL from the data; when absent, the ESPN URL is derived from the abbreviation. */
  logoUrl?: string | null;
}

/**
 * Team logo (ESPN CDN, see NOTICE.md). If there is no URL or the image fails to load,
 * it falls back to a locally drawn mark: the abbreviation inside a ring in the team color.
 */
function TeamMark({ abbr, className, logoUrl }: TeamMarkProps) {
  const src = logoUrl || espnLogo(abbr);
  const [failed, setFailed] = useState(false);
  if (src && !failed) {
    return <img className={`team-logo ${className}`} src={src} alt="" loading="lazy" onError={() => setFailed(true)} />;
  }
  return (
    <span className={`team-mark ${className}`} style={{ "--team-color": teamColor(abbr) } as CSSProperties} aria-hidden="true">
      {abbr}
    </span>
  );
}

export default TeamMark;
