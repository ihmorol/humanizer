/** The made-up sentence the public pages use to show how a version is chosen. Always labelled as an example. */
export const FACTS = ["Chattogram", "14%", "Q3 2026"] as const;
export type Fact = (typeof FACTS)[number];

export type Verdict = "out" | "stiff" | "used";
/** A sentence in pieces: `kept` holds a fact, `wrong` replaces one. */
type Piece = string | { kept: Fact } | { wrong: string; fact: Fact };
export type Version = { pieces: Piece[]; why: string; verdict: Verdict };

export const VERSIONS: Version[] = [
  {
    pieces: ["Dispatch delays at ", { kept: "Chattogram" }, " dropped by ", { wrong: "nearly 15%", fact: "14%" }, " in ", { kept: "Q3 2026" }, "."],
    why: "14% became nearly 15%",
    verdict: "out",
  },
  {
    pieces: [{ wrong: "The warehouse", fact: "Chattogram" }, " cut its dispatch delays by ", { kept: "14%" }, " in ", { kept: "Q3 2026" }, "."],
    why: "Chattogram is missing",
    verdict: "out",
  },
  {
    pieces: ["Dispatch delays at the ", { kept: "Chattogram" }, " warehouse fell ", { kept: "14%" }, " in ", { kept: "Q3 2026" }, "."],
    why: "Every fact kept, and it reads well",
    verdict: "used",
  },
  {
    pieces: ["A ", { kept: "14%" }, " reduction in dispatch delays was achieved by the ", { kept: "Chattogram" }, " warehouse in ", { kept: "Q3 2026" }, "."],
    why: "True, but reads stiff",
    verdict: "stiff",
  },
  {
    pieces: ["In ", { wrong: "Q3", fact: "Q3 2026" }, ", ", { kept: "Chattogram" }, " dispatch delays were ", { kept: "14%" }, " lower."],
    why: "The year is missing",
    verdict: "out",
  },
];

export function sentence(v: Version): string {
  return v.pieces.map((p) => (typeof p === "string" ? p : "kept" in p ? p.kept : p.wrong)).join("");
}

export function factState(v: Version, fact: Fact): "same" | "changed" {
  return v.pieces.some((p) => typeof p !== "string" && "kept" in p && p.kept === fact) ? "same" : "changed";
}
