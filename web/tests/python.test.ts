import { expect, test } from "vitest";
import { findPython } from "@/local/python";

// The practice worker needs a Python that has the worker's packages. Linux has no `python` command.
const only = (...good: string[]) => (p: string) => good.includes(p);

test("Linux finds python3, and a .venv in the project wins", () => {
  expect(findPython("/srv/h", "linux", {}, only("python3"))).toBe("python3");
  expect(findPython("/srv/h", "linux", {}, only("python3", "/srv/h/.venv/bin/python"))).toBe("/srv/h/.venv/bin/python");
});

test("Windows finds python, and the .venv has its own place there", () => {
  expect(findPython("C:/h", "win32", {}, only("python", "python3"))).toBe("python");
  expect(findPython("C:/h", "win32", {}, only("C:/h/.venv/Scripts/python.exe", "python"))).toBe("C:/h/.venv/Scripts/python.exe");
});

test("PYTHON wins, and without the packages the answer is null", () => {
  expect(findPython("/srv/h", "linux", { PYTHON: "/opt/py" }, only("/opt/py", "python3"))).toBe("/opt/py");
  expect(findPython("/srv/h", "linux", {}, () => false)).toBeNull();
});

test("a program that is not there, or has no packages, is not a Python", () => {
  expect(findPython("/nowhere", process.platform, { PYTHON: "/nowhere/python" }, undefined, [])).toBeNull();
});
