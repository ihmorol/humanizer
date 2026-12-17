import { expect, test } from "vitest";
import { PRIVACY, TERMS, type Section } from "@/lib/legal";

const text = (sections: Section[]) => sections.flatMap((s) => [s.title, ...s.body]).join("\n");

test("the privacy policy says where documents go and when they are deleted", () => {
  const t = text(PRIVACY);
  expect(t).toMatch(/StealthWriter/);
  expect(t).toMatch(/Anthropic/);
  expect(t).toMatch(/deleted 14 days after/);
});

test("the terms limit the service to non-academic use", () => {
  const t = text(TERMS);
  expect(t).toMatch(/graded academic work/);
  expect(t).not.toMatch(/Turnitin/i);
});
