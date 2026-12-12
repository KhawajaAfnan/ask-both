# Evals

Small tests run on Olostep on 13 December 2026. Treat them as a check, not a guarantee.

## Real websites: are the answers right?

39 questions across five Pakistani business sites (two clothing, two furniture, one lab), with the expected answers copied from the sites by hand. Every question was asked twice, without saved answers.

| | Round 1 | Round 2 |
|---|---|---|
| Right | 37 | 38 |
| Held back because the quote wasn't on the site | 1 | 0 |
| Missed an answer that was there | 0 | 0 |
| Wrong answer shown | 1 | 1 |

The wrong answer was the same both times: asked about alterations, the app replied with a line about customizing.

The first run scored 33 of 39 in both rounds. It led to two fixes: repeated paragraphs no longer use up space meant for other evidence, and the AI now sees five passages per question, not three. We also corrected three expected answers, because the app had read a page the hand check missed. The final score uses the same questions that led to those fixes, so expect a somewhat lower score on new sites.

## Real websites: are the contradictions real?

One run over the same five sites found 12 contradictions, and we judged each by hand. Nine were real, such as free shipping on prepaid orders against a flat delivery charge, and three were not. For example, one compared a rule for "home products" with a rule for "home accessories". Read both quotes before changing a site.

Results vary between runs: a later run on one of these sites found two contradictions, where this one found five. An empty list does not mean a site has none.

## Made-up shops: what happens when Olostep finds the wrong business?

Olostep's `/answers` always searches the web. These four shops don't exist, so it found other businesses with similar names and quoted them. That makes this a test of the quote check.

| | Result |
|---|---|
| Wrong answers shown | 0 of 16 |
| Held back because the quote wasn't on the site | 8 of 16 |
| Said the site doesn't answer, when it does | 3 of 16 |
| Right | 5 of 16 |
| Planted contradictions found | 1 of 4 |

So a small business that shares its name with others may see more "Couldn't confirm" answers, but not another business's facts.

## Run them

```
python -m evals.real           # real sites, about 200 to 400 credits
python -m evals.real_clashes   # lists contradictions to judge, up to 400 credits
python -m evals.run            # made-up shops, about 400 credits
```

The real sites will change, so check `real_cases.py` against them first.
