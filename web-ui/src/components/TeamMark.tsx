import type { CSSProperties } from "react";
import { teamColor } from "../services/teamColors";

interface TeamMarkProps {
  abbr: string;
  className: string;
}

/**
 * Team mark generated locally: the abbreviation inside a ring in the team's accent color.
 * Replaces third-party logo images (no hotlinked artwork; see docs/HISTORY.md).
 */
function TeamMark({ abbr, className }: TeamMarkProps) {
  return (
    <span className={`team-mark ${className}`} style={{ "--team-color": teamColor(abbr) } as CSSProperties} aria-hidden="true">
      {abbr}
    </span>
  );
}

export default TeamMark;
