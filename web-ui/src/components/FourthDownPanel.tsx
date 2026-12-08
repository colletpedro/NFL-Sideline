import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import type { Team } from "../services/types";
import {
  ACTION_LABEL,
  colorKey,
  fieldSpot,
  fourthTotals,
  modelHub,
  playClock,
  signed,
  type FourthGames,
  type FourthPlay,
  type ModelHubClient,
} from "../services/modelHub";

interface FourthDownPanelProps {
  gameId: string;
  awayTeam: Team;
  homeTeam: Team;
  client?: ModelHubClient;
}

function Play({ play }: { play: FourthPlay }) {
  const same = play.chosen === play.recommended;
  const values: [string, number | null][] = [["Go", play.go], ["FG", play.fg], ["Punt", play.punt]];
  return (
    <li className={`fdp-play${play.late ? " late" : ""}`}>
      <div className="fdp-when">
        {playClock(play.quarter, play.clock)} · 4th &amp; {play.toGo} at {fieldSpot(play.yardsToGoal)}
      </div>
      <div className="fdp-choice">
        <span>Chose</span>
        <span className={`fdp-tag ${play.chosen}`}>{ACTION_LABEL[play.chosen]}</span>
        {play.chosen === "go" && play.converted !== null && (
          <span className="fdp-result">{play.converted ? "converted" : "stopped"}</span>
        )}
        <span className="fdp-sep">·</span>
        <span>Model favored</span>
        <span className={`fdp-tag ${play.recommended}`}>{ACTION_LABEL[play.recommended]}</span>
        {same && <span className="fdp-result">same call</span>}
        {!same && play.close && <span className="fdp-result">close call</span>}
      </div>
      <div className="fdp-values" aria-label="Expected points of each option">
        {values.map(([label, v]) => (
          <span key={label} className={v === null ? "na" : undefined}>
            {label} {v === null ? "—" : signed(v, 2)}
          </span>
        ))}
        {play.pointsLeft !== null && play.pointsLeft > 0 && !same && !play.close && (
          <span className="left">{play.pointsLeft.toFixed(1)} pts left on the table</span>
        )}
      </div>
      {play.late && (
        <div className="fdp-late" title="Expected points do not take the score or the clock into account">
          Late game: EP doesn&apos;t account for the score
        </div>
      )}
    </li>
  );
}

/** Season of an nflverse game id (`2026_13_KC_BUF`), null when it does not start with a year. */
function gameSeason(gameId: string): number | null {
  const m = /^(\d{4})_/.exec(gameId);
  return m ? Number(m[1]) : null;
}

/**
 * The fourth downs of a finished game, from the model lab's per-season fourth_games file. Descriptive only: it shows what
 * each team chose, what the model favored and the points each option was worth. Hidden when the game is not in
 * the file (future game, other season) or when the file cannot be loaded.
 */
function FourthDownPanel({ gameId, awayTeam, homeTeam, client = modelHub }: FourthDownPanelProps) {
  const [data, setData] = useState<FourthGames | null | undefined>(undefined);

  const season = gameSeason(gameId);

  useEffect(() => {
    let cancelled = false;
    if (season === null) {
      setData(null);
      return;
    }
    client.getFourthGames(season).then(
      (d) => !cancelled && setData(d),
      () => !cancelled && setData(null),
    );
    return () => {
      cancelled = true;
    };
  }, [client, season]);

  const plays = data?.games?.[gameId];
  if (!plays || plays.length === 0) return null;

  const teams = [awayTeam, homeTeam].map((team) => ({
    team,
    plays: plays.filter((p) => colorKey(p.team) === colorKey(team.teamAbbr)),
  }));

  return (
    <section className="tactical fdp" aria-label="Fourth-down decisions">
      <div className="tac-head">
        <span className="t">Fourth Downs</span>
        <span className="s">Fourth-down model · {plays.length} in this game</span>
      </div>

      {teams.map(({ team, plays: tp }) => {
        const totals = fourthTotals(tp);
        return (
          <div key={team.teamAbbr} className="fdp-team">
            <div className="fdp-team-head">
              <span className="abbr">{team.teamAbbr}</span>
              {tp.length === 0 ? (
                <span className="sum">No fourth downs.</span>
              ) : (
                <span className="sum">
                  {totals.fourthDowns + totals.lateGame} fourth {totals.fourthDowns + totals.lateGame === 1 ? "down" : "downs"}
                  {" "}· went for it {totals.wentForIt} · {totals.pointsLeft.toFixed(1)} pts left on the table
                  {totals.lateGame > 0 && ` (${totals.lateGame} late-game ${totals.lateGame === 1 ? "play" : "plays"} not counted)`}
                </span>
              )}
            </div>
            {tp.length > 0 && (
              <ol className="fdp-list">
                {tp.map((p, i) => (
                  <Play key={`${p.quarter}-${p.clock}-${i}`} play={p} />
                ))}
              </ol>
            )}
          </div>
        );
      })}

      <p className="kick-note">
        Values are expected points of the next score of the half for the offense. Points left on the table = the best
        option minus the one chosen; calls under half a point apart are close calls, and either choice is reasonable.
        The last 10 minutes of the 4th quarter and overtime are shown but not counted, because the score matters
        there. Describes past plays; it does not predict anything. <Link to="/models/fourth">How this works →</Link>
      </p>
    </section>
  );
}

export default FourthDownPanel;
