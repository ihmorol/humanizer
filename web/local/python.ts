import { spawnSync } from "node:child_process";

/** Does this program run, and does it have the worker's packages? */
function hasPackages(python: string): boolean {
  return spawnSync(python, ["-c", "import docx, pypdf, playwright"], { stdio: "ignore", timeout: 20_000 }).status === 0;
}

/** A Python for the practice worker, or null. Linux has `python3` only. On Windows `python3` may be a link to the Store. */
export function findPython(
  root: string,
  platform: NodeJS.Platform | string = process.platform,
  env: Record<string, string | undefined> = process.env,
  works: (python: string) => boolean = hasPackages,
  names: string[] = platform === "win32" ? ["python", "python3"] : ["python3", "python"],
): string | null {
  const own = `${root}/.venv/${platform === "win32" ? "Scripts/python.exe" : "bin/python"}`;
  return [env.PYTHON, own, ...names].find((p) => p && works(p)) ?? null;
}
