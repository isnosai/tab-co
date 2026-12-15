# site/ — tabco.isnosai.com

The public, non-technical landing page for TAB-CO: what it is, why it exists, how a case works, what is already in place and what is missing, and how to take part. Engineers are pointed to this repository.

Static HTML and CSS, no build step, bilingual on one URL (`?lang=en`; Spanish by default). Everything reads without JavaScript. The page follows the LAB-CO page (github.com/isnosai/lab-co, `site/`) and reuses its page CSS.

## Files

| File | What it is |
|---|---|
| `index.html` | The page. Copy is in paired `<span class="es">` / `<span class="en">` |
| `charts.py` | Fills the generated blocks of `index.html` from the repository's own data (stdlib only) |
| `tabco-open-graph_1200x630.png` | Share image for WhatsApp, LinkedIn, Slack, email |
| `isnos-ai_tokens.css`, `isnos-ai_componentes.css`, `fuentes/`, `isnos*.svg`, favicons | Copied unchanged from the isnosai.com repo (`web/`). Do not edit here: change them there and copy again |

## Numbers

There are no model results yet: the page says so, and links to the LAB-CO pilot to show what results will look like. It also says that the cases were drafted with Claude Opus 5.5 and that the same model solved them blind during the reviews (round 3: 24/24 and 25/25, graded by the Opus 5.5 instance that maintains the rubrics, against the round 2 rubrics; not formally re-graded after later edits, though rounds 4 to 6 reread the work against several changed criteria), so that no reader later finds it in the logs first. The figures on the page come from:

- the task files (`tasks/*/task.json`, `tasks/*/metadata.co.json`, `documents/`) and the VAT case's reference computation (`authoring/tax/…/reference/compute.py`, named in its metadata);
- the review logs (`reviews/adversarial/*-pilot-rN.md`), `docs/taxonomia.md`, the repository `README.md` (the v0.5 roadmap row) and `pyproject.toml` (version, lab-core pin);
- outside the repository: Harvey's post (Fig. 1) and the Estatuto Tributario on secretariasenado.gov.co (arts. 600 and 868).

In detail:

- 24 + 25 = 49 criteria; 10 and 7 documents; 45-word close request; 4 and 5 estimated hours of a senior accounting assistant or junior contador público (`estimated_associate_hours`, written by the drafting model: the page says so and that no accountant has measured it).
- The VAT case: COP 17.347.442 of the COP 22.520.000 recorded as creditable is not credited (C-016), shown as «17,3 millones» (half-up); COP 19.878.000 to pay on the form, lines rounded to thousands (C-015), which nets the August credit note in this period, a point flagged for an expert (C-002), so Fig. 7 says so; the 17,3 million gap does not depend on that point. COP 14.060.000 of generator VAT (C-008); 77,01 % proration (C-003). The close case: COP 4.385.000 versus 4.835.000 (issue I-05).
- Fig. 1, Harvey LAB: more than 1.200 tasks in 24 practice areas and more than 75.000 expert-written criteria («Introducing Harvey’s Legal Agent Benchmark», harvey.ai blog, 2026-05-06, opened 2026-12-15).
- 92.000 UVT (Estatuto Tributario art. 600, T2 source S-16 and `volatile_facts`); the UVT is readjusted every year (art. 868, secretariasenado `pr035.html#868`, opened 2026-12-15).
- About 150 validated cases in 12 areas, private (holdout), plus about 45 public ones: `docs/taxonomia.md` says the targets are for validated holdout tasks, with a public dev set of roughly 30 % of that size. The public pilots never count toward the area targets. v0.5: about 40 validated cases in 6 areas (`README.md` roadmap).
- T2 rows marked «por confirmar»: C-019 (generator VAT and art. 258-1) and C-002 (credit note); C-016 and C-022 are flagged on points the rows do not state (`OFF_ROW_FLAGS`).
- Seven review rounds; rounds 4 to 7 with no blocker or major; round 3 was the last with blind solvers, and rounds 5 to 7 reviewed only the previous round's diff (each log's «Scope» line); round 4 edited the wording of 6 criteria and round 5 of 1; the three examples are R1-T1-01, R2-T2-T-02 and R2-BR-01.
- The page itself was reviewed adversarially: `reviews/adversarial/2026-12-15-site-s1.md` to `-s4.md`.

Five blocks are generated: the all-or-nothing illustration (Fig. 3, one square per criterion of the close case, marked as an illustration), the criteria by type (Fig. 4), where the VAT recorded as creditable goes (Fig. 7, from `compute()`, with its summary line), one mark per review round (Fig. 8) and the areas (Fig. 9). The same script checks the copy typed by hand against the data and fails on a mismatch. It checks, in ES and EN:

- these typed counts: criteria per case and in total, documents, the close case's e-mails, problems, the trap situations, the words of the request, hours (whole hours only, and the two cases must differ), review rounds and the run of clean rounds, public cases, flagged criteria (VAT case only) and the rows that depend on them, areas, the v1.0 target, the public share (read from `docs/taxonomia.md`), the v0.5 roadmap row, the criterion type that is most frequent in each case (a tie fails), the version and the lab-core pin, the 92.000 UVT threshold, and that each case asks for one Excel and one Word file;
- the VAT figures typed in the copy: the 17,3 million gap (asserted equal to the difference between the two amounts due), the generator's VAT and the proration ratio; that most of the recorded VAT is not credited (Fig. 7 title); and that C-002 is still flagged while the Fig. 7 line says «por confirmar»;
- each snippet as many times as the page types it (the rounds sentence is in Lo principal and in the title of Fig. 8), counted only where a reader sees it: not in HTML comments or attribute values other than `class`, `href` and `lang`;
- that the public, non-retired cases are exactly the two the page describes, and all drafts (otherwise it asks for new copy);
- that both quoted requests equal their task's instructions, and that each English translation names the same files;
- for every issue row of both cases: the severity dots and label, the document chips (ES and EN labels), that the rows run from most to least severe with routine and trap rows last, and which rows carry «por confirmar» (`CONFIRM_ROWS`, each resting on a flagged criterion of that issue). Every flagged criterion must be in `CONFIRM_ROWS` or `OFF_ROW_FLAGS`, so a new flag asks whether its row needs the mark.

A round is clean when every «Verdict: N blockers, M majors» line of its log says 0 and 0 and no findings table lists a blocker or major; a log with no such line (rounds 1 and 2) must show a blocker or major in its findings table, and the newest log must have the line. Logs must be named `reviews/adversarial/YYYY-MM-DD-pilot-rN.md`, numbered 1..N, with dates that never go back.

```bash
python3 site/charts.py           # from the repository root; regenerates the <!-- gen:NAME --> blocks and writes the page only if the typed copy also matches
python3 site/charts.py --check   # writes nothing; fails on a stale block or wrong typed copy, and lists every error at once
```

`pytest` runs the `--check` form (`tests/test_site_page.py`), so `make test` covers it. CI also runs it in its own job (`site`) on pull requests and on pushes to `main`, `develop`, `release/**` and `hotfix/**`.

It does not check: the close case's COP amounts, invoice and cheque numbers and dates; article and decree numbers; the round 3 scores; «rondas 4 a 6 lo releyeron»; «la ronda 3 fue la última en resolver los casos a ciegas» and «las rondas 5 a 7 revisaron solo los cambios»; «Dos errores de registro»; «6 en la ronda 4 y 1 en la 5»; the round tags of the three examples; the earthquake date; «más de seis meses»; criterion C-018's summary in Fig. 3; the wording of the English translations; Harvey's figures (quoted from its post); the reading time (11 minutes: the Spanish prose outside the figures, about 2.200 words, at 200 words a minute, as on the LAB-CO page); and the share image `tabco-open-graph_1200x630.png` («49 criterios · 2 casos piloto en borrador · sin resultados todavía»; its source is not in the repository). A count typed in a new place is not checked until it is added to `typed_copy()`. A third public case, a case that leaves draft, or a review round with a blocker or major makes it fail and asks for new copy rather than new numbers. When a task, its criteria or the review logs change, run the script and check the figures above. When the first model tests land, replace the "Todavía no hay resultados" notice with the results, and say on the page that they are pilot results on draft cases, not a leaderboard, while the cases are drafts (methodology).

## Preview

```bash
python3 -m http.server 8812 --directory site    # http://localhost:8812/  and  /?lang=en
```

Brand check (from the isnosai.com repo): `CARPETA=../tab-co/site bash .claude/skills/isnos-ui/revisar.sh`. Its one failure today, a second shadow in `isnos-ai_componentes.css` (`.oscuro .marco`), comes from the isnosai.com file itself; this page does not use `.marco`.

## Deploy

Not deployed yet. Like every isnos ai site, it is deployed only with the vps-infra tools on the Mac mini (D-0012), never with a raw rsync. It needs, once: a Cloudflare DNS record for `tabco`, an edge config and checks in vps-infra (as for `labco.isnosai.com`), and a clone of this repository on the Mac mini.

```bash
# on the Mac mini
cd ~/Documents/personal/isnos/sitios/tabco.isnosai.com && git pull
cd ~/Documents/personal/projects/vps-infra
tools/deploy-site.sh tabco.isnosai.com ~/Documents/personal/isnos/sitios/tabco.isnosai.com/site        # preview
tools/deploy-site.sh tabco.isnosai.com ~/Documents/personal/isnos/sitios/tabco.isnosai.com/site --yes  # deploy
```

`*.md` files and everything in `.deployignore` (`charts.py`, `__pycache__/`, `*.pyc`) are never published.
