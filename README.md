# Ask Both

**Try it live: [ask-both.vercel.app](https://ask-both.vercel.app).** The two finished examples open right away.

**Shop websites give customers conflicting answers, and owners don't notice.** We tested five real business websites, and four contradicted themselves. Ask Both finds those mistakes before a customer does.

| Website | One page says | Another page says |
|---|---|---|
| Zellbury | "Shop any 3 items—Get Free Delivery, Instantly" | "Free delivery is offered on orders containing 4 or more products." |
| Outfitters | "All orders may take up to 3 working days" | "Orders will be delivered in 5-7 working days in regular days" |
| Interwood | "We have a 30-day return policy" | "Unless the product is defective, damaged or different from what you ordered, once your item has been delivered, we do not offer any refunds or exchanges." |
| Habitt | "Free delivery and installation in Karachi, Lahore, Islamabad..." | "Delivery Charges for Karachi, Lahore, Islamabad, Rawalpindi, and Hyderabad will apply" |

These quotes were on each public website on 13 December 2026. The sites may have changed since.

Enter your website and a rival's. Ask Both puts a customer's questions to each site, shows the answers side by side with the page they came from, and tells you what to fix on yours. It also lists the offers each brand is running and writes ads in two versions for you to A/B test.

It looks for three things:

- places where your own site tells customers two different things, such as "free nationwide delivery" on the homepage and delivery charges on the shipping page
- questions your rival answers and you don't
- answers that leave out something a customer needs

You can also type your own question and get both sites' answers.

## How it uses Olostep

| Step | Endpoint |
|---|---|
| Find the useful pages on each site | `/maps` |
| Read up to 12 pages per site | `/scrapes` |
| Work out what customers of this kind of business ask | `/answers` |
| Grade each site on each question | `/answers`, one call per site |
| Read any extra page an answer quoted | `/scrapes` |
| Look for contradictions on your site | `/answers`, one call per topic |
| Write the ads | `/answers` |

Olostep is the only outside service, so no other AI key is needed.

## Why you can trust an answer

Olostep's `/answers` also searches the web, so it can return facts about a different business with a similar name. To guard against that, every answer must come with a quote, and the code checks that the quote is really on the site. If it isn't, the app says "Couldn't confirm" and leaves the answer out. A contradiction is shown only when both quotes are found on your site. Whether they really conflict is the AI's judgement, so read both before you change anything.

Each ad is tied to one confirmed fact that isn't part of a contradiction. The code drops ads with numbers the fact doesn't contain, and ads with stock promises such as "no hidden costs". It can't catch every overstatement, so read each ad before you publish it.

Suggested text has blanks for facts the site doesn't give, such as `[number of days]`.

## How well it works

We asked 39 questions about five real business sites, twice, and compared the answers with ones copied from the sites by hand. The app got 37 and then 38 right, and showed one wrong answer each time. Of the 12 contradictions it found on those sites, we judged 9 to be real. The final score came after two fixes prompted by the same questions, so expect a little less on new sites. [The evals](evals/README.md) give the method, the first scores and the mistakes.

## Run it

Needs Python 3.11 or later and an Olostep API key.

```
python -m venv .venv
.venv/Scripts/activate        # macOS or Linux: source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env          # then add your key
uvicorn app:app
```

Open http://127.0.0.1:8000. A new comparison takes two to three minutes and uses roughly 190 Olostep credits, plus about 40 for each question you type. Results are saved in `.cache`, so repeating one is free. Delete that folder to start fresh.

Run the tests with `pip install pytest` and `python -m pytest`.

## Host it

On [Vercel](https://vercel.com), import this repo and add two environment variables: `OLOSTEP_API_KEY` and `ASKBOTH_PUBLIC` set to `1`. On [Render](https://render.com), choose New, then Blueprint, and pick this repo; `render.yaml` does the rest. Render asks for a card even for its free plan. Either way the key stays on the server.

With `ASKBOTH_PUBLIC=1`, each visitor gets 3 new comparisons and 10 questions a day, and the whole site gets 10 and 40. Before each paid run the app checks the real Olostep balance and stops while 300 credits are still left. The two finished examples and any comparison already run stay free to open. To change the limits, edit `agent/limits.py`.

The daily counts are kept in memory, so they are exact only on a host that runs one process, such as Render. Vercel can start several copies that each keep their own count, so there the credit check is the real stop. Free Render services sleep when idle, so the first visit can take about a minute.

## Develop without credits

Set `ASKBOTH_LOCAL_LLM` to the address of a local OpenAI-compatible model server, such as `llama.cpp`. The app then reads pages directly and uses that model instead of Olostep. This is for development only: it can't read pages that need a browser.

## Limits

- "Doesn't say" means the answer wasn't on the pages we read. It may be elsewhere on the site.
- The questions are suggested by AI, not collected from real customers.
- A business that shares its name with others may see more "Couldn't confirm" answers.
- The contradiction search can find different ones each time, and an empty list doesn't mean there are none.
- An ad's quote is checked to be on the site, but the quote may not fully support the ad's wording.
- The grading can miss an answer that is on the page. Open the source before acting on it.
- Sites whose `robots.txt` refuses automated readers are left alone.
- There are no accounts. A public copy relies on the limits described under Host it.
