# Freeze words: keeping research terms out of the humanizer's hands

Read this the first time you build a start pack in a conversation.

## Why freeze

A humanizer swaps words for synonyms. On ordinary words that is the point. On a research term it makes a **tortured phrase**: "metered block" becomes "meter block", "finite difference" becomes "finite distinction", "break-even point" becomes "equal-gain point", "PINN" becomes "PAU". A reader sees nonsense, a reviewer sees a paper mill, and the fusion loses that sentence from every copy. StealthWriter's **Freeze Keywords & Phrases** setting keeps a listed term exactly as it is.

Freezing has a cost too. Every frozen word is text the humanizer cannot rewrite, and frozen text reads like the original AI draft. So freeze the terms whose change would be an error, and leave the rest free.

## What to freeze

- **Named methods, models and algorithms**: PINN, L-BFGS, conjugate gradient, AMG preconditioner, warm start.
- **Defined quantities and the paper's own terms**: break-even point, setup cost, accuracy gate, metered block, held-out set. A term the paper defines once and then uses again must keep its exact wording, or the reader can't follow it.
- **Hardware and measurement names**: CPU package, GPU board, RAPL, NVML, energy counter.
- **Acronyms and symbol names written as words**: CPU, GPU, CG, L2, FP64.
- **Hyphenated technical compounds**: second-order, cell-centred, seven-point, per-query.
- **Proper names**: tools, datasets, places and people the text names.

## What not to freeze

- Ordinary words, even frequent ones: method, result, cost, energy, model, time, data.
- Generic two-word phrases that the script picks up from repetition: "new query", "whole output", "same rule". Drop them from the list.
- Anything in the math, citations or labels. Those are kept out of the humanizer input anyway and come back from the original.
- Whole sentences or clauses. If a sentence must not change at all, it is better left out of the chunk and kept under a `NOT HUMANIZED` comment.

## How many

About 15 to 25 per chunk of 900 to 1,000 words. `start_segment.py` marks the top 20 as "yes" and shows 10 more as optional. Fewer is better when the chunk is short. If the site caps the number of terms, the list is ranked, so the user enters them from the top.

## How the script ranks them

`scripts/freeze_terms.py` finds candidates in the chunk and ranks them by how often the whole source file uses them, weighted by kind: two- and three-word terms that recur (weight 3), hyphenated compounds (2), acronyms (1.5) and capitalised names (1). Terms in `project-terms.txt` always come first, so a term frozen in one section is frozen in the next. A shorter term used only inside a longer one ("AMG" only in "AMG preconditioner") is dropped, since freezing the longer one covers it.

The script can't tell a research term from a recurring ordinary phrase. Read the list before showing it:

1. Remove generic phrases.
2. Add any defined term or method the script missed, even if it appears once ("Latin hypercube").
3. Keep the exact spelling the paper uses, with its hyphens, capitals and British or American spelling.
4. When you change the list, write the final list to the chunk's `freeze_NN.txt` and fix the table in `start.md`, so the aligner checks the same terms the user froze.

## The project term list

`project-terms.txt` sits next to the segment folders (by default `work/project-terms.txt`). `start_segment.py` adds every frozen term to it. Edit it by hand to remove a term that turned out to be generic, or to add the paper's key terms before the first segment. Lines starting with `#` are comments.

## After the copies come back

Give the aligner the same list with `--terms freeze_NN.txt`. A candidate that lost a frozen term gets a `TERM:` flag. Even with freezing on, some copies still drop a term, usually by rewording the sentence around it ("the classical solver" becomes "the standard method"). Treat that like any other meaning change: prefer a copy that kept the term, and if none did, put the term back in the readability pass (step 5), which is a fix of 2 or 3 words.
