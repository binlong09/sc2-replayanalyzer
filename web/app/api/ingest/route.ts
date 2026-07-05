import { NextResponse } from "next/server";
import { upsertReport } from "@/lib/db";
import type { Report } from "@/lib/types";

// Guard: set INGEST_TOKEN in production. When unset (local dev), ingest is
// open - the app is meant to run on localhost against a file DB.
export async function POST(req: Request) {
  const token = process.env.INGEST_TOKEN;
  if (token) {
    const auth = req.headers.get("authorization") ?? "";
    if (auth !== `Bearer ${token}`) {
      return NextResponse.json({ error: "unauthorized" }, { status: 401 });
    }
  }

  let report: Report;
  try {
    report = (await req.json()) as Report;
  } catch {
    return NextResponse.json({ error: "invalid JSON" }, { status: 400 });
  }
  if (!report?.replay_hash || !Array.isArray(report.players) || !Array.isArray(report.findings)) {
    return NextResponse.json(
      { error: "not a sc2ra report (replay_hash/players/findings required)" },
      { status: 400 },
    );
  }

  try {
    await upsertReport(report);
  } catch (e) {
    return NextResponse.json(
      { error: `db write failed: ${e instanceof Error ? e.message : String(e)}` },
      { status: 500 },
    );
  }
  return NextResponse.json({ ok: true, hash: report.replay_hash });
}
