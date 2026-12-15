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

There are no model results yet: the page says so, and links to the LAB-CO pilot to show what results will look like. It also says that the cases were drafted with Opus 5.5 and that the same model solved them blind during the reviews (round 3: 24/24 and 25/25, graded by another Opus 5.5 instance), so that no reader later finds it in the logs first. Every figure on the page comes from the task files (`tasks/*/task.json`, `tasks/*/metadata.co.json`), the review logs (`reviews/adversarial/`) or `docs/taxonomia.md`:

- 24 + 25 = 49 criteria; 10 and 7 documents; 45-word close request; 4 and 5 estimated hours (`estimated_associate_hours`, written by the drafting model: shown with `.ilustrativo`).
- COP 19.878.000 to pay versus COP 2.531.500 if all the ledger's input VAT is taken (T2 C-015), a COP 17,3 million gap; COP 14.060.000 of generator VAT (T2 C-008); 77,01 % proration (T2 C-003); COP 4.385.000 versus 4.835.000 (T1 issue I-05).
- 92.000 UVT (Estatuto Tributario art. 600, T2 source S-16); the UVT is readjusted every year (art. 868, secretariasenado `pr035.html#868`, opened 2026-12-15).
- About 150 validated cases in 12 areas, private (holdout), plus about 45 public ones: `docs/taxonomia.md` says the targets are for validated holdout tasks, with a public dev set of roughly 30 % of that size. The public pilots never count toward the area targets.
- T2 rows marked «por confirmar»: C-019 (generator VAT and art. 258-1) and C-002 (credit note); C-016 and C-022 are flagged on points the rows do not state.
- Seven review rounds; rounds 4 to 7 with no blocker or major, but round 4 edited the wording of 6 criteria and round 5 of 1 (r5 and r6 scope lines); the three examples are R1-T1-01, R2-T2-T-02 and R2-BR-01.
- The page itself was reviewed adversarially: `reviews/adversarial/2026-12-15-site-s1.md` and later rounds.

The area chart and the all-or-nothing illustration (one square per criterion of the close case, marked as an illustration) are generated. The same script then checks the copy typed by hand against the data, and fails on a mismatch. It checks every place, in ES and EN, where the page types a count of criteria, documents, problems, words, hours, review rounds, public cases, areas, the v1.0 target and the ~30 % public share; that the public cases are all drafts while the copy calls them drafts; that both quoted requests equal their task's instructions; and the severity dots and document chips of every issue row of both cases:

```bash
python3 site/charts.py           # from the repository root; rewrites only the <!-- gen:NAME --> blocks, then checks
python3 site/charts.py --check   # changes nothing; fails on a stale block or a wrong typed count
```

It does not check COP amounts, percentages, article numbers or the round 3 scores, and a count typed in a new place is not checked until it is added to `typed_copy()`. When a task, its criteria or the review logs change, run the script and check the figures above. When the first model tests land, replace the "Todavía no hay resultados" notice with the results, and say on the page that they are pilot results on draft cases, not a leaderboard, while the cases are drafts (methodology).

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

`*.md` files and everything in `.deployignore` (`charts.py`) are never published.
