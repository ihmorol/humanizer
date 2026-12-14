Unattended run for the humanizer worker. There is no user: never ask questions, never open a browser, never run StealthWriter.

Use the stealth-humanizer skill, Round 1 (fuse), on one chunk of plain business prose (not LaTeX). STEALTH_PLAIN=1 is already set, so the scripts treat $ as money.

- Original chunk: {original} ({n_paras} paragraphs, separated by blank lines)
- StealthWriter copies with V2 sentence colors and links: {copies}/v*.json
- Scripts: .claude/skills/stealth-humanizer/scripts/

Do this:
1. python .claude/skills/stealth-humanizer/scripts/freeze_terms.py "{original}" --project-terms "{terms}" --out "{copies}/freeze.md" --save-project "{terms}"
2. python .claude/skills/stealth-humanizer/scripts/align_versions.py "{original}" "{copies}"/v*.json --terms "{terms}" --out "{copies}/align.md"
3. Fuse by the skill's rules: start from the base copy, copy sentences exactly, replace only sentences that fail the meaning checks, keep every number, name and term, no spaced dashes, no semicolons, fixes of 2 or 3 words only.
4. If no copy has a faithful version of a paragraph, keep the original paragraph and say so in the log.

Output file: {out}
Write only the fused text there: exactly {n_paras} paragraphs, in the original order, separated by one blank line. No headings, notes or code fences.

Write the round log to {log}: the base copy, the source of every sentence, every edit, and a "Things to check" list for the operator.
