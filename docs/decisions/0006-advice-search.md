# 6. How the advice is searched

**Decision.** Two searches run for each question: one for the same words (BM25) and one for the same meaning
(`bge-small-en-v1.5`, on the processor). Their lists are joined by rank. A code such as T0832 in the question is
looked up directly.

**Other choices.** Words alone, meaning alone, two other small networks, and a second network that sorts the results.

**How it was chosen, including the mistake.** The first choice was made on 40 questions: meaning search with
`all-MiniLM-L6-v2` alone looked best there. On 36 fresh questions it found the right passage among the first five in
only 44 % of the cases, less than plain word search with 58 %. The difference on the 40 questions had been luck.

After that, all 76 questions were used for choosing, and 48 new ones were written and put aside before any search had
seen them. They were used once, after the decision:

| Right passage among the first five | 76 questions for choosing | 48 final questions |
|---|---|---|
| Words alone | 58 % | 42 % |
| Words and meaning (used) | 67 % | 60 % |

Most final questions avoid the words of the passage on purpose (38 of 48). There, words alone find 32 % and both
together 50 %.

**Why it is good enough.** The reports ask with fixed questions made from the verdict and not with free text, and a step
without a fitting source is refused. A missed passage makes a report plainer, not wrong.

**Cost.** One more network of 34 MB, and about a tenth of a second for each question. Four in ten final questions still
miss. All questions were written by the author and not by plant operators.

Results: `ai/results/advice.json` and `ai/results/advice-models.json`. Repeat: `make advice`.
