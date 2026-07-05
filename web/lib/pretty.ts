const FRIENDLY: Record<string, string> = {
  ChronoBoostEnergyCost: "Chrono Boost",
  CalldownMULE: "MULE",
  ScannerSweep: "Scan",
  SupplyDrop: "Supply Drop",
  SpawnLarva: "Inject",
  NexusMassRecall: "Mass Recall",
  BatteryOvercharge: "Battery Overcharge",
  PunisherGrenades: "Concussive Shells",
  ShieldWall: "Combat Shield",
  BlinkTech: "Blink",
  WarpGateResearch: "Warp Gate",
  zerglingmovementspeed: "Metabolic Boost",
  GlialReconstitution: "Glial Reconstitution",
  InterferenceMatrix: "Interference Matrix",
};

const LVL =
  /^(Protoss|Terran|Zerg)(Ground|Air|Infantry|Vehicle|VehicleAndShip|Ship|Flyer|Melee|Missile)?(Weapons|Armors?|Plating|Attacks|Shields)Level(\d)$/;

export function pretty(name: string): string {
  if (FRIENDLY[name]) return FRIENDLY[name];
  const m = LVL.exec(name);
  if (!m) return name;
  const domain = m[2] ? m[2].replace(/(.)([A-Z])/g, "$1 $2") + " " : "";
  return `+${m[4]} ${domain}${m[3]}`;
}

export function fmtTime(seconds: number): string {
  const s = Math.floor(seconds);
  return `${Math.floor(s / 60)}:${String(s % 60).padStart(2, "0")}`;
}
