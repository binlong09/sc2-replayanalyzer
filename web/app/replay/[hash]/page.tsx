import Link from "next/link";
import { notFound } from "next/navigation";
import { getReport } from "@/lib/db";
import { fmtTime } from "@/lib/pretty";
import Viewer from "./Viewer";

export const dynamic = "force-dynamic";

export default async function ReplayPage({
  params,
}: {
  params: Promise<{ hash: string }>;
}) {
  const { hash } = await params;
  const report = await getReport(hash);
  if (!report) notFound();

  return (
    <>
      <h1>{report.map}</h1>
      <div className="sub">
        {report.players
          .map(
            (p) =>
              `${p.name} (${p.race}${p.pid === report.winner_pid ? ", winner" : ""})`,
          )
          .join(" vs ")}
        {" · "}
        {fmtTime(report.game_length_s)}
        {" · build "}
        {report.base_build ?? "?"}
        {" · "}
        {String(report.played_at).slice(0, 16).replace("T", " ")}
        {" · "}
        <Link href="/" style={{ textDecoration: "underline" }}>
          all games
        </Link>
      </div>
      <Viewer report={report} />
    </>
  );
}
