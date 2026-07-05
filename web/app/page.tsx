import Link from "next/link";
import { allFindingsWithContext, listGames } from "@/lib/db";
import { fmtTime } from "@/lib/pretty";
import { EARLY_GAME_S, LIVE_MIN_BUILD, mainPlayerName, summarize } from "@/lib/summary";

export const dynamic = "force-dynamic";

export default async function Home({
  searchParams,
}: {
  searchParams: Promise<{ [key: string]: string | string[] | undefined }>;
}) {
  const sp = await searchParams;
  const live = sp.live === "1";
  const games = await listGames();
  const findings = await allFindingsWithContext();
  const player =
    (typeof sp.player === "string" && sp.player) || mainPlayerName(games) || "";
  const summary = player
    ? summarize(games, findings, player, live ? LIVE_MIN_BUILD : null)
    : null;

  const shownGames = live
    ? games.filter((g) => (g.base_build ?? 0) >= LIVE_MIN_BUILD)
    : games;

  return (
    <>
      <h1>Games</h1>
      <div className="sub">
        {games.length} ingested
        {" · "}
        <Link href={live ? "/" : "/?live=1"} style={{ textDecoration: "underline" }}>
          {live ? "showing live patch only - show all" : "show live patch (5.0.16+) only"}
        </Link>
      </div>

      {summary && (
        <div className="panel">
          <h2>
            {summary.player}: {summary.games} games ({summary.wins}W-{summary.losses}L
            {summary.unknown ? `-${summary.unknown}U` : ""}), {summary.cleanGames} with
            clean macro{live ? " - live patch" : ""}
          </h2>
          <table className="games" style={{ maxWidth: 640 }}>
            <tbody>
              {summary.byCode.map((c) => (
                <tr key={c.code}>
                  <td className="tnum">{c.code}</td>
                  <td className="tnum">
                    {c.count} findings in {c.games} games
                  </td>
                  <td className="tnum muted">
                    {c.majors} major · {(c.count / summary.games).toFixed(1)}/game
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
          {summary.recurring.length > 0 && (
            <>
              <h2 style={{ marginTop: 12 }}>Recurring patterns (same window across games)</h2>
              <ul style={{ margin: 0, paddingLeft: 18, fontSize: 13 }}>
                {summary.recurring.map((p, i) => (
                  <li key={i}>
                    {p.code} around {fmtTime(p.windowStartS)}-{fmtTime(p.windowEndS)} in{" "}
                    {p.games} games ({Math.round(p.share * 100)}%)
                    {p.windowStartS < EARLY_GAME_S && (
                      <span className="muted">
                        {" "}
                        - likely a build-order flaw, not an in-game slip
                      </span>
                    )}
                  </li>
                ))}
              </ul>
            </>
          )}
        </div>
      )}

      <div className="panel">
        <table className="games">
          <thead>
            <tr>
              <th>Played</th>
              <th>Map</th>
              <th>Matchup</th>
              <th>Result</th>
              <th>Length</th>
              <th>Build</th>
              <th>Findings</th>
            </tr>
          </thead>
          <tbody>
            {shownGames.map((g) => {
              const me = g.players.find((p) => p.name === player) ?? g.players[0];
              const opp = g.players.find((p) => p.pid !== me?.pid);
              return (
                <tr key={g.hash}>
                  <td className="tnum">
                    <Link href={`/replay/${g.hash}`}>
                      {g.played_at?.slice(0, 16).replace("T", " ") || "?"}
                    </Link>
                  </td>
                  <td>
                    <Link href={`/replay/${g.hash}`}>{g.map}</Link>
                  </td>
                  <td>
                    {me?.name} ({me?.race?.[0]}) v {opp?.name} ({opp?.race?.[0]})
                  </td>
                  <td>
                    <span className={`result-${me?.result}`}>{me?.result}</span>
                  </td>
                  <td className="tnum">{fmtTime(g.game_length_s)}</td>
                  <td className="tnum muted">{g.base_build ?? "?"}</td>
                  <td>
                    {(["major", "moderate", "minor"] as const).map((sev) =>
                      g.findingCounts[sev] ? (
                        <span key={sev} className={`badge sev-${sev}`} title={sev}>
                          {g.findingCounts[sev]}
                        </span>
                      ) : null,
                    )}
                  </td>
                </tr>
              );
            })}
            {!shownGames.length && (
              <tr>
                <td colSpan={7} className="muted">
                  no games yet - ingest with: python -m sc2ra &lt;replay-or-dir&gt; --post
                  http://localhost:3000/api/ingest
                </td>
              </tr>
            )}
          </tbody>
        </table>
      </div>
    </>
  );
}
