import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import type { Team } from "../services/types";
import {
  colorKey,
  kickersBeforeWeek,
  modelHub,
  SIGNAL_LABEL,
  type FgDetail,
  type ModelHubClient,
} from "../services/modelHub";
import { teamColor } from "../services/teamColors";

interface KickerComparisonProps {
  awayTeam: Team;
  homeTeam: Team;
  season: number;
  week: number;
  client?: ModelHubClient;
}

function signed(value: number): string {
  const fixed = value.toFixed(1);
  return value > 0 ? `+${fixed}` : fixed === "-0.0" ? "0.0" : fixed.replace("-", "−");
}

/**
 * Field goals over expected for both teams' kickers, from the model lab's fg.json, using only kicks from
 * weeks before this game. Missing or invalid model data hides the panel instead of breaking the page.
 */
function KickerComparison({ awayTeam, homeTeam, season, week, client = modelHub }: KickerComparisonProps) {
  const [model, setModel] = useState<FgDetail | null | undefined>(undefined);

  useEffect(() => {
    let cancelled = false;
    client.getModel("fg").then(
      (d) => !cancelled && setModel(d.key === "fg" ? d : null),
      () => !cancelled && setModel(null),
    );
    return () => {
      cancelled = true;
    };
  }, [client]);

  if (model === undefined || model === null) return null;
  const k = model.kickers;
  if (k.season !== season) return null;

  const teams = [awayTeam, homeTeam].map((team) => ({ team, lines: kickersBeforeWeek(k, team.teamAbbr, season, week) }));
  const all = teams.flatMap((t) => t.lines);
  const lastWeek = Math.min(week - 1, k.throughWeek);
  const span = Math.max(3, ...all.map((l) => Math.max(Math.abs(l.fgoeLow90), Math.abs(l.fgoeHigh90))));
  const pos = (v: number) => `${((v + span) / (2 * span)) * 100}%`;

  return (
    <section className="tactical kickers" aria-label="Kicker field goals over expected">
      <div className="tac-head">
        <span className="t">Kickers vs Expected</span>
        <span className="s">
          {lastWeek >= 1 ? `Through week ${String(lastWeek).padStart(2, "0")}` : "Before kickoff"} · FG model v{model.champion.version}
        </span>
      </div>

      {all.length === 0 ? (
        <div className="tac-empty">No field goal attempts before this game.</div>
      ) : (
        teams.map(({ team, lines }) => lines.map((line) => (
          <div key={`${team.teamAbbr}-${line.kickerId}`} className="kick-row">
            <div className="kick-id">
              <span className="abbr">{team.teamAbbr}</span>
              <span className="name">{line.kicker}</span>
              <span className="rec">{line.made}/{line.attempts} made · {line.expected.toFixed(1)} expected</span>
            </div>
            <div
              className="kick-range"
              role="img"
              aria-label={`${signed(line.fgoe)} field goals over expected, 90% range ${signed(line.fgoeLow90)} to ${signed(line.fgoeHigh90)}`}
            >
              <span className="zero" style={{ left: pos(0) }} />
              <span
                className="ci"
                style={{
                  left: pos(line.fgoeLow90),
                  width: `calc(${pos(line.fgoeHigh90)} - ${pos(line.fgoeLow90)})`,
                  background: teamColor(colorKey(team.teamAbbr)),
                }}
              />
              <span className="dot" style={{ left: pos(line.fgoe) }} />
            </div>
            <div className={`kick-val ${line.signal}`}>
              <span className="fgoe">{signed(line.fgoe)}</span>
              <span className="sig">{SIGNAL_LABEL[line.signal]}</span>
            </div>
          </div>
        )))
      )}

      <p className="kick-note">
        Expected = what a league-average kicker makes from the same distances, scored by a model that never saw
        {" "}{k.season} kicks. Bar = 90% range; a kicker is called above or below expected only after
        {" "}{k.minSignalAttempts} kicks and when the range excludes zero. Describes past kicks; it does not predict this
        game. <Link to="/models/fg">How the model works →</Link>
      </p>
    </section>
  );
}

export default KickerComparison;
