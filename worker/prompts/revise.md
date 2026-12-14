Unattended run for the humanizer worker. There is no user: never ask questions, never open a browser, never run StealthWriter.

Use the stealth-humanizer skill, Round {round} (revise), on one chunk of plain business prose. STEALTH_PLAIN=1 is set.

- Original chunk: {original} ({n_paras} paragraphs)
- Copies: {copies}/v*.json, alignment: {copies}/align.md, log so far: {log}
- Round {prev} ({copies}/round-{prev}.txt) scored {prev_score}% human on StealthWriter V2 "Check for AI". Only the percentage is available, no flagged sentences.
- Best so far: round {best} at {best_score}% ({copies}/round-{best}.txt).

Follow the skill's references/feedback-loop.md for a score with no flagged sentences. Start from round {best}'s text. Change only sentences the copies' V2 colors marked red or that you edited yourself, using faithful candidates the log shows you have not tried. Keep the meaning exact.

Output file: {out}
Write only the text there: exactly {n_paras} paragraphs, same order, one blank line between them. No headings, notes or code fences.

Append this round to {log}: each change (S number, old source -> new source, why) and an updated "Things to check" list.
