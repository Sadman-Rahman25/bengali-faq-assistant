# Deploying the app on Streamlit Community Cloud

A private prototype for testing. About ten minutes.

## Before you start: make the GitHub repository private

`deploy/` holds the operations manuals' text: the chunks, and the index
built from them. Anything in a public repository can be read by anyone, so
make the repository private **before** the commit that adds `deploy/` is
pushed:

GitHub → the repository → **Settings** → **General** → **Danger Zone** →
**Change visibility** → **Make private**.

## Deploy

1. Go to **share.streamlit.io**, sign in with GitHub, and allow it access to
   private repositories when asked.
2. **Create app** → deploy from GitHub, then fill in:

   | Field | Value |
   |---|---|
   | Repository | `Sadman-Rahman25/bengali-faq-assistant` |
   | Branch | `main` |
   | Main file path | `app.py` |

3. Open **Advanced settings**:
   - **Python version: 3.11**. The app was tested on 3.11, and Community
     Cloud reads no file for this, so choose it here. To change it later,
     delete the app and deploy it again.
   - **Secrets**: paste these three lines, with your real values between
     the quotes:

     ```toml
     GROQ_API_KEY = "your-groq-key"
     GEMINI_API_KEY = "your-gemini-key"
     FORBIDDEN_FIGURES_KEY = "the-same-value-as-in-your-.env"
     ```

     `FORBIDDEN_FIGURES_KEY` must be the value the committed
     `deploy/out/forbidden.hashed.json` was built with (see **Answer
     checks** below).

     Nothing else. Do not add `BFA_DEV`: the developer switch stays off.
4. **Deploy**. The first start installs the packages in `requirements.txt`
   (a few minutes), then copies the data from `deploy/` into place. That
   copy makes no embedding calls.
5. Keep it private: the app's **Settings** → **Sharing** → **Only specific
   people can view this app**, then invite testers by email. Community
   Cloud allows one private app at a time.

## Check it works

- Ask **মাইগ্রেশন লোন কারা নিতে পারে?** You should get the reviewed FAQ
  answer, with the line saying it is a reviewed answer.
- Ask **ঋণ নেওয়ার আগে সদস্যকে কত সঞ্চয় জমা দিতে হয়?** You should get a
  generated answer that says the figures are Progoti's.
- Open the **FAQ** and **Test yourself** tabs.

## Good to know

- **Daily limits.** Groq allows 200,000 tokens a day (one generated answer
  uses about 4,000). Gemini allows 1,000 embeddings a day (one per
  question). When either limit is reached, the page says so in Bengali and
  English, and asks people to try again later.
- **Nothing written on the server is kept.** The question log
  (`out/demo_meta.jsonl`) and the token count reset whenever the app
  restarts.
- **To update the app,** push to `main`; it redeploys by itself. If the
  corpus, the index or an FAQ question changed, first run
  `python deploy_data.py --build`, check it says `clean`, and commit
  `deploy/` too. If only the forbidden figures changed
  (`forbidden_build.py`), `python deploy_data.py --forbidden` is enough.
- **Answer checks.** The bundle carries the post-filter's forbidden figures
  as keyed hashes (HMAC-SHA256, `deploy/out/forbidden.hashed.json`), never
  the figures themselves. The key, `FORBIDDEN_FIGURES_KEY`, is in `.env`
  locally and in the app's Secrets, never in git. To make or change it:
  `python -c "import secrets; print(secrets.token_hex(32))"`, put the value
  in both places, run `python deploy_data.py --forbidden`, and commit
  `deploy/`. If the file or the key is missing, or the key is not the one
  the file was built with, the app answers nothing and says "the answer
  checks could not be loaded" — it never answers unchecked.
  `deploy_data.py --check` fails if the hashes are stale, built with
  another key, or a raw figure gets into the bundle.
- **Withheld data.** `livestock_grow_2026_0032` (two staff members'
  personal mobile numbers) is in no deployed file. `deploy_data.py --check`
  proves it, and fails if the chunk is ever put back.
