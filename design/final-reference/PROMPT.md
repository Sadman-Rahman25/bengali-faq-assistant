# Build the final locked design: Field Assistant (Home, FAQ, Test yourself)

You are the design chat for the BRAC Microfinance Field Assistant (Streamlit app, repo `E:\Brac_bOt\bengali-faq`, private GitHub `Sadman-Rahman25/bengali-faq-assistant`). The design is now **locked**. Your job is to build it in the app, on desktop and mobile, in light and dark, in English and Bangla. Build it, don't redesign it. If something can't be done in Streamlit, use the closest fallback listed below and tell me in your report.

## 0. Before you start

1. Work in the design worktree `E:\Brac_bOt\bengali-faq-design-b`. Run `git status` and `git log --oneline -5`, then check whether `note-fix` and `quiz-en` are already merged into `main`.
   - If both are merged, rebase `design-b` onto `main` first.
   - If they are not merged, build on `design-b` as it is and say so in the report. Don't merge or push anything yourself.
2. Copy the reference pack I'm attaching into `design/final-reference/` in the worktree. It contains:
   - `screens/*.png`: full-page screenshots of the three final desktop pages in English, light (`*-light-en.png`) and dark (`*-dark-en.png`). **They are the visual source of truth.**
   - `reference/*.html`: the same three pages as standalone HTML, with all the CSS values, SVG paths, shadows and animations. Open them in Chrome to see the motion, and read their CSS for exact numbers.
   - `assets/`: the logo, illustration, photos, stitch and lotus SVGs. If the repo already has the same file under another name, reuse the repo's copy instead of adding a duplicate.
3. Read the current app's theme, language and CSS code before you change anything. Reuse the existing language switch (বাংলা/English) and theme switch (light/dark). Don't add new ones.

**Hard rules, unchanged from before:**
- Never commit secrets: `.env`, `st.secrets`, API keys.
- Don't touch `data/processed` or `out/forbidden.json`.
- Keep `livestock_grow_2026_0032` excluded from deployed files.
- Don't add call centre numbers.
- Don't install third-party plugins that haven't been audited.
- Review records are labelled "Pilot review", never a person's name.

## 1. Design tokens

### Fonts (Google Fonts)
- **Bricolage Grotesque:** English headings, weights 700–800 with tight tracking. Hero heading 84–92px with letter-spacing about −3px.
- **Anek Latin:** English body text and UI.
- **Hind Siliguri:** all Bangla text, in every place. Use weights 400, 600 and 700 only. Don't use negative letter-spacing on Bangla. Bangla headings need line-height ≥ 1.2, and Bangla body text needs 1.6–1.7.

### Colours

| Token | Light | Dark |
|---|---|---|
| page background | `#FFFFFF` | `#1A151C` |
| header band (hero) | `#B8006B` | `#4A0A2E` |
| band controls (language pill and theme button background) | `#C22480` | `#6B1F4A` |
| text / ink | `#231F20` | `#F4EEF3` |
| muted text | `#4D4F53` | `#B8AEBB` |
| grey tile | `#F3F0F4` (FAQ items `#F5F2F6`) | `#241E27` |
| pink tile | `#FBEFF6` | `#2E1A28` |
| dark tile | `#231F20` | `#2A232D` |
| border / hairline | `#ECE8ED` | `#3A323E` |
| primary button | `#B8006B` | `#D1007E` |
| brand accent / focus ring | `#EC008C` | `#FF8CCB` |
| link | `#B8006B` | `#FF8CCB` |
| clause highlight | `#FCD9EC` | `#6B1F4A` with white text |
| Dabi mark | `#80379B` | `#B275C9` |
| Progoti mark | `#007161` | `#4FB8A4` |
| quiz "Next question" button | `#231F20` | `#D1007E` (magenta in dark) |

### Shadows
In light mode, shadows have a faint magenta tint. In dark mode, use black only and no tint.

| Element | Light | Dark |
|---|---|---|
| tile | `0 1px 2px rgba(35,31,32,.06), 0 18px 34px -22px rgba(92,0,52,.32)` | `0 2px 4px rgba(0,0,0,.4), 0 20px 40px -20px rgba(0,0,0,.7)` |
| dark tile | `0 2px 4px rgba(0,0,0,.18), 0 22px 40px -22px rgba(0,0,0,.6)` | same as the dark tile row above |
| tile hover | lift 4px with a stronger shadow | lift 4px with a stronger shadow |
| framed photo | `0 2px 4px rgba(0,0,0,.16), 0 32px 54px -22px rgba(40,0,22,.65)` | black, about 0.7 alpha |

### Radius
- Tiles: 24px.
- FAQ items: 20px.
- Quiz options: 18px.
- Chips and pills: 999px.
- Photo frames: 6px.

## 2. Shared pieces (build these once and reuse them)

1. **Header band.**
   - Magenta band containing: the white BRAC logo (80px), a thin divider, "Field Assistant" in Bricolage 18/700, and nav links (Ask, FAQ, Test yourself) with a 3px white underline on the active link.
   - On the right: the language pill (the selected option is white with magenta text) and a round theme button.
   - The band continues down behind each page's hero.
2. **Drifting stars.**
   - About 42 small white dots (2–5px) at random positions in each hero band.
   - Each one drifts up about 46px and back, with opacity moving between 0.15 and 0.55, over 6–14s, alternating.
   - Use a seeded random so their positions stay the same on every rerun.
   - Home uses about 22; FAQ and Test yourself use 42.
3. **Needle stitch line: the official BRAC stitch curve, sewn in once.**
   - Path, in viewBox `0 0 900 310`: `M0 310 C60 220 140 175 260 155 C380 135 470 150 585 152 C720 160 850 90 900 0`
   - Style: white, dash pattern `10 6 2 6`, round caps, opacity 0.9. The middle gap is filled.
   - Animation: a mask path with `pathLength="1"` reveals the line over 2.6s with a 0.7s delay, while a small needle (a white line plus an eye ellipse) travels the same path with `animateMotion rotate="auto"` and fades out at the end. It plays once and then stays still.
   - **Placement, per page:** use the exact values in the reference HTML, anchored to the bottom of the band.
     - **Home:** the full 1320px curve sits low behind the question card. Only the bottom-left piece and the piece rising on the right show, passing just under the illustration.
     - **FAQ:** an 850px curve that starts right of the text and rises behind the framed photo. Its tip shows at the top right.
     - **Test yourself:** the same as FAQ, at 830px.
   - **Rule:** the line must never cross any text, the question card, the photo or the illustration. Check this in every screenshot, including Bangla, where text is taller, and mobile.
4. **Stitched seam inside boxes (nakshi katha hem).**
   - A dash-dot outline `10 6 2.5 6`, 1.6px wide, inset 7–9px from the box edge, with a corner radius equal to the box radius minus the inset.
   - It uses `currentColor`. Light: grey tiles `#D6C6D9`, pink tiles `#E9AED0`, dark tiles `rgba(255,255,255,.32)`. Dark mode: `rgba(255,255,255,.14)` on grey or dark tiles, and `rgba(255,140,203,.35)` on pink tiles.
   - Use it on:
     - every Home tile and "Already checked" card;
     - every FAQ item (closed items light, an open item pink) and the "Not in the list?" box;
     - quiz option buttons (white seam on the right answer), the feedback panel and the "This round" panel.
5. **Stitched underline:** an 84px magenta dash-dot line under section headings ("What you can do here", "Already checked", and each FAQ topic heading). Use `#FF8CCB` in dark mode.
6. **Nakshi lotus:** `assets/nakshi-lotus.svg` is an eight-petal stitched flower that uses `currentColor`. Use magenta at about 0.35–0.4 opacity in light mode, and `#FF8CCB` at about 0.35 in dark mode.
7. **Kantha rows:** 2–4 wavy running-stitch rows, a sine wave with amplitude 5–7px and wavelength about 240px, dash `10 6 2.5 6`. One row is magenta; the rest are faint (white on dark backgrounds, magenta at low opacity on light ones).
8. **Framed photo:** a white frame with 12px padding (10px on Home), the caption "Photo: BRAC" / "ছবি: ব্র্যাক" on the bottom strip aligned right, a 3:2 image, tilted −3° (FAQ, Home tile) or +3° (Test yourself), and the framed-photo shadow. Dark mode: frame `#EDE6EC`, photo `filter: brightness(.92)`. Photos are always in their real colours, with no magenta or duotone overlay.
9. **Footer:** "Answers come from the operations manuals and may be incomplete. Check the printed manual before acting." on the left, and "BRAC Microfinance Programme" on the right.

## 3. Pages (desktop, 1280px)

### Home ("Ask")
- **Hero:**
  - Heading "Ask the manual.", with words rising in on load.
  - Subtitle: "Rules, limits and products from the Dabi and Progoti manuals, answered with the clause they come from."
  - The line illustration on the right floats gently.
  - Stars and the needle stitch (bottom placement).
  - The white question card overlaps the bottom of the band. It has:
    - the label "Your question in Bangla, English or Banglish";
    - an "Example in …" tag;
    - the input and the magenta **Ask** button.
- **"What you can do here"** (stitched underline), on a 6-column grid:
  - **Row 1, wide tile: "Every answer shows its clause".**
    - On the left: the text, then a white **Answer** card containing a one-line answer and a "From Dabi § 5.4" tag.
    - On the right: a manual page card (manual name, §, highlighted heading, a 2-line excerpt), with two faint sheets fanned out behind it.
    - A short magenta dash-dot connector with dot ends joins the Answer card to the highlighted heading.
    - **Use a real reviewed FAQ answer and its real clause text here, not my placeholder.**
  - **Row 1, narrow tile:** the framed poultry photo, "Practise with a quick quiz", "10 questions a round, each answer checked against the manual.", and a "Start a round" link.
  - **Row 2, wide tile (dark):** "Browse by topic", "Open the checked answers for one topic.", kantha rows (one magenta), then topic chips: দাবি (purple), প্রগতি (green), ঋণসীমা, সার্ভিস চার্জ, সঞ্চয়, বিমা, ফর্ম. Each chip links to the FAQ filtered by that topic.
  - **Row 2, narrow tile:** "Ask the way you talk", with three chat bubbles labelled Bangla, English and Banglish.
- **"Already checked":** three cards (F-08, F-32, F-48 PDF form) and a "See all 48 in the FAQ" link.
- **Removed:** the "Checked by a person" counter tile and the falling topic pills.

### FAQ
- **Hero:**
  - Heading "Checked answers."
  - Subtitle "The 48 questions field officers ask most, each checked against the Dabi and Progoti manuals."
  - The framed textile photo on the right, tilted −3°.
  - Stars and the needle stitch.
- **Search card** overlapping the band: a search input and filter chips (All, Dabi, Progoti, Loans, Savings, Insurance, Forms), each with a count.
- **Answers:**
  - Grouped by topic headings, each with a stitched underline.
  - Each item shows the F-number, the question, programme marks and a chevron.
  - **Open item:**
    - On the left, two-thirds of the width: label and value rows (no numbered circles), the note, then the clause link "Read Dabi §1.1.1" with its colour mark, a "বাংলায় পড়ুন" / "Read in English" pill and "Ask a follow-up".
    - On the right: the nakshi lotus, about 210px.
    - A suspended product shows a "From the product list" tag. F-48 shows a magenta "Download the form (PDF)" button.
- **"Not in the list?":** a dark box with a white "Ask a question" button.

### Test yourself
- **Hero:**
  - Heading "Test yourself."
  - Subtitle "10 questions a round from the Dabi and Progoti manuals. Every answer shows the clause it comes from."
  - The framed boat photo on the right, tilted +3°.
  - Stars and the needle stitch.
- **Left column:**
  - "Question 1 of 10, products".
  - The question in Bricolage 52/800 (smaller for long questions).
  - If the English version is unreviewed: "English version not yet reviewed." with the Bangla question underneath.
  - A 2×2 grid of options. Each option has an A–D key, the value and a tag slot on the right. Alignment doesn't shift before or after answering.
  - After answering:
    - The right option turns magenta with "✓ Right answer". This is the only tag on the right option.
    - A wrong pick turns dark, struck through, with "Your answer".
    - The other options dim.
    - A feedback panel slides in with the title "Right. It's 18%." / "Not this time. It's 18%.", the explanation, "Read Progoti §5.3.3", and **Next question**.
  - Before answering: a small lotus, "Pick an answer. The clause it comes from opens straight after.", and two kantha rows.
- **Right panel "This round":**
  - A big score "0/0 right so far".
  - Ten progress marks: magenta square for right, outlined circle for wrong, ringed circle for the current question, grey for still to do. Then a legend.
  - "Start a new round".
  - A stitched divider, then "How a round works" with three steps: Pick one of four answers. Read the clause it comes from. After 10, see your score.
  - A large faint lotus peeking from the bottom-right corner.
- **Motion:** the right option pops, a wrong option shakes, and the feedback panel slides up.

## 4. Mobile (≤ 640px; test at 390px)

- **Header:**
  - The band has the logo (68px), a short "EN" / "বাংলা" pill and the theme button.
  - Navigation moves to a **bottom tab bar**: জিজ্ঞাসা / প্রশ্নোত্তর / নিজেকে যাচাই, or Ask / FAQ / Test yourself. It has icons, and the active tab sits in a pink pill. Copy it from our earlier B mobile screens already in the app or design files.
- **Hero:**
  - Heading 44–52px, subtitle 17px.
  - Stars: about 20.
  - **Home:** the illustration goes below the subtitle at about 80% width, centred, then the question card. The needle stitch uses a short official curve (about 360px) peeking at the bottom right behind the card, or is hidden if it can't avoid text.
  - **FAQ and Test yourself:** the framed photo goes full width under the subtitle, tilted −2° / +2°. The stitch is a short curve that starts below the subtitle and goes behind the photo.
- **Home tiles:** one column, in this order: clause tile (Answer card above the page card, connector hidden), quiz tile, topic tile (chips wrap), talk tile. Then the "Already checked" cards stacked.
- **FAQ:**
  - The search card stays full width. The filter chips become one horizontally scrollable row.
  - An open item stacks each label above its value. The lotus is hidden, or about 110px centred at the bottom.
- **Test yourself:**
  - "This round" turns into a compact strip above the question: score and 10 marks.
  - Options use 2 columns when every option is short (≤ 12 characters), otherwise 1 column.
  - The feedback panel is full width with a full-width Next button.
  - "How a round works" moves below the options.
- **General:** tap targets are at least 44px, there is no horizontal page scroll, and the seam inset drops to 6px.

## 5. Dark theme

Swap every token using the table in section 1, and match `screens/*-dark-en.png` and `reference/*-dark-en.html`. On top of that:
- Text inputs inside cards use `#1A151C` so they stand out from the `#241E27` card. Quiz key badges, small white buttons and step numbers become `#3A323E`.
- The theme button shows a sun icon in dark mode, with the label "Switch to light theme".
- The band is `#4A0A2E`, stars are white at the same opacity, and the needle stitch is white at 0.7.
- Dark tiles become `#2A232D`. Chips on dark tiles are `#3A323E`, except Dabi and Progoti, which keep their dark-mode colours.
- **Quiz:** the right answer is `#D1007E` with white text. A wrong answer is `#F4EEF3` with `#1A151C` struck-through text. The feedback panel is `#3A1830` (right) or `#2A232D` (wrong). The Next button is magenta.
- The search card, question card and FAQ open item are `#241E27`, with a `#3A323E` hairline.
- Body text contrast must pass WCAG AA in both themes. Check the muted text in particular.

## 6. Bangla mode

Every visible string switches language, including headings, buttons, tags, captions, the footer, aria labels and the page title. Use Bangla digits (০–৯) in Bangla mode.

**Main strings:**

| English | Bangla |
|---|---|
| nav: Ask / FAQ / Test yourself | জিজ্ঞাসা / প্রশ্নোত্তর / নিজেকে যাচাই |
| Ask the manual. | ম্যানুয়ালকে জিজ্ঞাসা করুন। |
| Home subtitle | দাবি ও প্রগতি ম্যানুয়ালের নিয়ম, সীমা ও পণ্য। প্রতিটি উত্তরের সঙ্গে থাকে সেই ধারা। |
| Your question in Bangla, English or Banglish | আপনার প্রশ্ন, বাংলা, ইংরেজি বা বাংলিশে |
| Ask | জিজ্ঞাসা করুন |
| What you can do here | এখানে যা করতে পারেন |
| Every answer shows its clause | প্রতিটি উত্তরের সঙ্গে ধারা |
| Open the manual text behind any answer and check it yourself before acting. | যে লেখা থেকে উত্তর এসেছে, খুলে নিজে মিলিয়ে নিন, তারপর কাজ করুন। |
| Answer / From Dabi § 5.4 | উত্তর / দাবি § ৫.৪ থেকে |
| Practise with a quick quiz | ছোট কুইজে অনুশীলন করুন |
| 10 questions a round, each answer checked against the manual. | প্রতি রাউন্ডে ১০টি প্রশ্ন, প্রতিটি উত্তর ম্যানুয়ালের সঙ্গে মিলিয়ে দেখা। |
| Start a round | রাউন্ড শুরু করুন |
| Browse by topic / Open the checked answers for one topic. | বিষয় ধরে দেখুন / একটি বিষয়ের যাচাই করা উত্তরগুলো খুলুন। |
| Ask the way you talk | যেভাবে কথা বলেন, সেভাবেই জিজ্ঞাসা করুন |
| Already checked / See all 48 in the FAQ | ইতিমধ্যে যাচাই করা / প্রশ্নোত্তরে সব ৪৮টি দেখুন |
| Checked answers. | যাচাই করা উত্তর। |
| FAQ subtitle | মাঠকর্মীরা সবচেয়ে বেশি যে ৪৮টি প্রশ্ন করেন, প্রতিটি দাবি ও প্রগতি ম্যানুয়ালের সঙ্গে মিলিয়ে যাচাই করা। |
| Search … | প্রশ্নোত্তরে খুঁজুন, যেমন: সঞ্চয় বা বিমা |
| All / Dabi / Progoti / Loans / Savings / Insurance / Forms | সব / দাবি / প্রগতি / ঋণ / সঞ্চয় / বিমা / ফর্ম |
| Read Dabi §1.1.1 | ধারাটি পড়ুন: দাবি § ১.১.১ |
| Read in English / বাংলায় পড়ুন | (the pill always shows the *other* language) |
| Ask a follow-up | আরও জিজ্ঞাসা করুন |
| Download the form (PDF) | ফর্ম নামান (PDF) |
| From the product list | পণ্যের তালিকা থেকে |
| Not in the list? / Ask it in your own words… / Ask a question | তালিকায় নেই? / নিজের ভাষায় জিজ্ঞাসা করুন। উত্তরের সঙ্গে ধারাও থাকবে। / প্রশ্ন করুন |
| Test yourself. | নিজেকে যাচাই করুন। |
| Quiz subtitle | প্রতি রাউন্ডে দাবি ও প্রগতি ম্যানুয়াল থেকে ১০টি প্রশ্ন। প্রতিটি উত্তরের সঙ্গে থাকে সেই ধারা। |
| Question 1 of 10 | প্রশ্ন ১ / ১০ |
| ✓ Right answer / Your answer | ✓ সঠিক উত্তর / আপনার উত্তর |
| Right. It's 18%. / Not this time. It's 18%. | ঠিক! উত্তর ১৮%। / এবার হয়নি। সঠিক উত্তর ১৮%। |
| Next question / See your score | পরের প্রশ্ন / ফলাফল দেখুন |
| This round / right so far | এই রাউন্ড / এখন পর্যন্ত সঠিক |
| Right / Wrong / Still to do | সঠিক / ভুল / বাকি |
| Start a new round | নতুন রাউন্ড শুরু করুন |
| How a round works + 3 steps | রাউন্ড যেভাবে চলে: চারটি উত্তরের একটি বেছে নিন। / উত্তরটি কোন ধারা থেকে, পড়ে নিন। / ১০টি শেষে আপনার স্কোর দেখুন। |
| Pick an answer. The clause it comes from opens straight after. | একটি উত্তর বেছে নিন। সঙ্গে সঙ্গে ধারাটি খুলে যাবে। |
| Photo: BRAC | ছবি: ব্র্যাক |
| Footer | উত্তর অপারেশন ম্যানুয়াল থেকে নেওয়া এবং অসম্পূর্ণ হতে পারে। কাজের আগে ছাপানো ম্যানুয়াল দেখে নিন। · মাইক্রোফাইন্যান্স কর্মসূচি, ব্র্যাক |

If the app already has a Bangla string for any of these, keep the existing one and list the differences in your report.

## 7. Content rules (all must hold)

- **প্রাণী, never পশু**, everywhere in our own text: UI strings, FAQ answers, quiz questions and options, the answer-generation prompt, and examples. So গবাদিপশু → গবাদিপ্রাণী, পশুর → প্রাণীর, and so on.
  - Search the whole repo and report the count you changed per file.
  - In reviewed FAQ and quiz items, make the change and record it as "Pilot review: wording পশু→প্রাণী". Don't change anything else in those items.
  - **Don't edit retrieved manual chunk text.** If a quoted manual excerpt on screen contains পশু, list it in the report and leave it as it is for now.
- Spell it **ফর্ম**, not ফরম.
- English must say "declining rate" and "existing loan".
- No English gloss after Sadhin, Nirvorota, Goti, Unmesh or Prottasha.
- Don't invent figures. The only numbers in the chrome are the real counts: 48 FAQ answers, 10 per quiz round, 2 manuals. Placeholders in `[brackets]` in the reference must be filled from real reviewed content, or the element left out.
- Photos are BRAC photos with the "Photo: BRAC" credit. Don't add new photos.

## 8. Streamlit implementation notes

- **CSS:** put it in one stylesheet with CSS custom properties for both themes (`[data-theme="dark"]`, or however the app already switches). Inject it once.
- **Decorative SVG:** stars, stitch, seams, lotus and kantha rows go in via `st.markdown(..., unsafe_allow_html=True)`.
  - SMIL `animateMotion` and CSS keyframes play when the HTML is first rendered. Make sure a Streamlit rerun doesn't restart the needle on every interaction. Render the hero band only once per page view if you can (for example, a session-state flag that adds a `.sewn` class to skip the animation after the first view).
- **Scroll-driven parallax** (illustration and title on Home): Streamlit scrolls inside its own container, so `scroll(root)` won't fire. Either use `scroll(nearest)` / a `view()` timeline on the hero, or drop the parallax. It's optional.
- **Typewriter example in the question box:** only build it if it doesn't interfere with typing, focus or Bangla input. Otherwise use a static placeholder ("যেমন: প্রগতি লোনের সার্ভিস চার্জ কত?").
- **FAQ accordion:** if you keep `st.expander`, restyle it to match (seam, radius, shadow, chevron). Put the open-answer content in `st.columns([2, 1])` with the lotus in the narrow column, and hide that column on mobile.
- **Quiz options:** these are `st.button`s styled as the option tiles. The pop and shake animations come from the class each option gets after a rerun.
- **Reduced motion:** under `prefers-reduced-motion: reduce`, turn off every animation. The stitch shows fully drawn, the needle is hidden and the stars stay still.
- **Accessibility:** decorative SVGs get `aria-hidden="true"`. Show a visible focus ring (`#EC008C` light, `#FF8CCB` dark). Mark Bangla text with `lang="bn"`. The page title follows the selected language.

## 9. Verify before reporting

1. **Screenshots:** take Playwright screenshots of all 3 pages × desktop 1280 and phone 390 × light and dark × English and Bangla, which makes **24 screenshots**. Save them to `design/final-check/`. Compare the desktop light English shots side by side with `design/final-reference/screens/`.
2. In each screenshot, check:
   - the stitch crosses no text, photo or card;
   - nothing is cut off and there's no horizontal scroll;
   - Bangla headings aren't clipped;
   - dark-mode contrast is OK.
3. Run the gate: `qa-bug-hunt/tools/checks.sh` with `PW=1`. It must pass.
4. Restart Streamlit after you change any file other than `app.py`.
5. **Report back:** a short list of what was built, what fell back and why, the পশু→প্রাণী counts, any manual excerpts still containing পশু, any Bangla strings that differed, and the screenshot paths. Commit on `design-b` with a clear message. **Don't push or merge until I've checked the screenshots.**

## 10. Out of scope
- The React rewrite.
- New pages.
- Changes to retrieval, prompts or data, other than the প্রাণী wording.
- The Magic UI demo effects: globe, vanishing search, confetti, marquee and animated list.
