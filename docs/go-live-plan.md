# AI Assistant: plan and estimate for go-live

30 November 2026

## Summary

The demo proves the core idea: an assistant running on our own servers that answers questions from your documents. It was built quickly to show that this works. It is not yet ready for real users.

This document lists the work needed to take it live, with an estimate for each item.

**Total for go-live (items 1 to 13): 242 to 311 hours.**

The ranges are wide because the model and the hardware are not chosen yet. The sizing work in item 6 will let us narrow them.

Estimates cover design, development and testing. Monthly hosting cost is separate and is covered under item 6.

## What the demo already does

- Answers questions from a set of documents and says so when the documents do not contain the answer.
- Users log in. An administrator creates users.
- Documents can be uploaded and removed, and the assistant uses the change straight away.
- Conversations are saved per user.
- A simple web console for the demo: users chat in it, and an administrator uploads documents and manages users.
- Everything runs on our own server. No question or document is sent to an outside AI provider.

## What it does not do yet

- Every user gets answers from every document. Access cannot be limited to some users.
- It has no protection against misuse, such as attempts to make it ignore its rules or answer off-topic questions.
- Answer quality has not been measured against real questions.
- It runs on a development machine without a graphics card, so answers are slow. Loading a large set of documents takes hours, and nothing in it has been tuned for speed.
- Documents are loaded by hand. Nothing keeps them in step with GitBook.
- There is no chat window to put on a website.
- The web console is a bare demo screen, not a designed product. It is not built for thousands of documents.
- There is no monitoring and there are no limits on how often someone can call it.

## Required for go-live

| # | Item | Hours |
|---|---|---|
| 1 | Guardrails | 20 to 24 |
| 2 | Answer quality | 30 to 35 |
| 3 | Document categories and access | 16 to 24 |
| 4 | Separate AI model service | 16 to 24 |
| 5 | GitBook sync | 10 to 12 |
| 6 | Server sizing and choice of hosting | 16 to 24 |
| 7 | Production deployment | 20 to 28 |
| 8 | Chat widget | 18 to 24 |
| 9 | Security hardening | 16 to 20 |
| 10 | New web application | 28 to 32 |
| 11 | Speed of indexing and answers | 20 to 24 |
| 12 | Testing and launch support | 24 to 32 |
| 13 | Documentation and handover | 8 |
| | **Subtotal** | **242 to 311** |

Each item below says what will be done and, briefly, how we will do it.

### 1. Guardrails (20 to 24 hours)

Rules and checks that keep the assistant safe and on topic.

**What will be done**

- Refuse attempts to override its instructions or reveal them.
- Stay on the subject of the documents and decline unrelated requests politely.
- Block abusive or harmful content in both questions and answers.
- Never reveal personal or confidential details that appear in a document the user may not see.
- A fixed set of misuse attempts that we run before every release, so a later change cannot quietly weaken the protection.

**How we will do it**

- **Clearer standing instructions.** We rewrite the rules the assistant is given before every conversation. This is the first layer only: a model can be talked out of its instructions, so the layers below do not depend on it.
- **A check on every question before the model sees it.** Questions that are far too long, abusive, or that try to change the assistant's rules are stopped and get a short, polite fixed reply.
- **No matching document, no improvised answer.** If nothing in the documents is close enough to the question, the assistant gives a fixed "I can't help with that" reply. Today it always passes the nearest passages to the model, even when they are unrelated.
- **A check on every answer.** There are two ways to do this: hold the answer for a moment until it is checked, or show it straight away and withdraw it if it fails. We will test both and use the one that keeps answers fast.
- **Access is enforced by the search, not by the model.** Text a user may not see is never given to the model, so it cannot leak it. This is built in item 3.
- **A list of known trick questions** that runs automatically with every release and must pass before the release goes out.

### 2. Answer quality (30 to 35 hours)

Today we judge answers by reading them. Before go-live we need to measure them.

**What will be done**

- Build a test set of questions with the expected answers (about 50 to 100 questions).
- Improve the instructions given to the model: tone, length, format, and what to do when the answer is uncertain.
- Improve how the right passages are found. This includes searching by exact words as well as by meaning, which matters for product names and error codes.
- Show the source page under each answer, so users can check it.
- Compare model sizes on the test set and choose the smallest one that is good enough. This decides the server cost in item 6.

**How we will do it**

- **A scorecard.** We write the questions from the documents themselves and check the correct answer to each against its source page. The assistant is scored against this list automatically.
- **One change at a time.** Each change to the instructions, the search or the model is run against the scorecard and kept only if the score goes up.
- **Two searches combined.** Today the assistant searches by meaning only. We add a search by exact words and merge the two results.
- **A model comparison.** We run the same scorecard on two or three model sizes and report a table of score, speed and cost with the model we chose.

### 3. Document categories and access (16 to 24 hours)

Group documents into categories and decide which users may get answers from each. Today every user gets answers from every document.

**What will be done**

- Categories that an administrator can create, rename and remove.
- Each document belongs to one or more categories, and each user is given the categories they may use.
- A user gets answers only from documents in their categories. This applies from the next question after a change.
- Apply a category to a whole folder or GitBook space at once, instead of one page at a time.
- A new document is restricted until someone gives it a category, so nothing becomes visible to everyone by accident.
- A category cannot be removed while documents still use it.
- Keep a record of who changed access and when.

**How we will do it**

- **A label on every document and every user.** A category is a label. When a user asks a question, the search looks only at documents that share a label with that user.
- **The limit is applied inside the search itself.** A restricted document is never found for the wrong user, so its text never reaches the model and cannot appear in an answer. We do not rely on the model to keep it secret.
- **Categories taken from the existing structure.** The folders and GitBook spaces the documents already sit in become the first list of categories. Administrators can change it afterwards in the administration screens.
- **A one-off bulk assignment** of the existing documents by folder or GitBook space.
- **Automatic tests for every rule.** Each release checks that a user without a category gets nothing from its documents.
- **A change history** stored with every access change and shown in the administration screens.

### 4. Separate AI model service (16 to 24 hours)

Move the AI model out of this project into its own service, so the assistant, the widget and your other systems can all use the same one.

**What will be done**

- Its own project and deployment.
- An access key for each system that uses it, so usage can be seen and limited per system.
- A queue, so a busy period slows answers down instead of failing them.
- The assistant keeps working unchanged; it is pointed at the new service by an address.

**How we will do it**

- **A small entry point in front of the model** that checks the access key, counts usage per system and holds requests in line when the model is busy.
- **A standard interface.** The service speaks the same interface most AI tools already support, so your other systems can connect without custom work.
- **A switch-over with no downtime.** We run the new service next to the current setup in the test environment, compare the answers, then point the assistant at it by changing one setting.

### 5. GitBook sync (10 to 12 hours)

Keep the assistant's documents in step with GitBook automatically.

**What will be done**

- When a page is published, changed or removed in GitBook, the assistant picks it up within minutes and updates only that page.
- Map each GitBook space to a category, so access rules follow automatically.
- Handle GitBook's own formatting (hints, tabs, embedded content) so it does not confuse the answers.

**How we will do it**

- **GitBook keeps a copy of your content for us.** Its Git Sync feature saves every published change to a private store that our server can read. GitBook notifies our server when something changes, and we fetch only the pages that changed.
- **A simple table of space to category**, managed in the administration screens, decides who may see the pages of each space.
- **A clean-up step** turns GitBook's special blocks into plain text before the assistant reads them.
- **A nightly comparison** between GitBook and the assistant as a safety net, in case a notification was missed.

This assumes GitBook's Git Sync feature is available on your plan. If it is not, we use the GitBook API instead.

### 6. Server sizing and choice of hosting (16 to 24 hours)

Work out what hardware is needed and where to host it.

**What will be done**

- Test the chosen model on two or three graphics card sizes and measure how fast it answers with 1, 10 and 50 people asking at once.
- Compare hosting providers on price, location of the data, and how easily capacity can be added.
- Deliver a short recommendation with the expected monthly cost and the number of users it supports.

**How we will do it**

- **Rent, don't buy.** We rent each server type by the hour for a few days, so the test costs little.
- **Simulated users** ask the scorecard questions from item 2 at the same time. We record how long the first word and the full answer take.
- **A one-page comparison** of providers and server sizes, with our recommendation and the reasons.

As a first indication only, a single server with a suitable graphics card usually costs between USD 500 and USD 1,500 a month, depending on the provider and the model size. The recommendation will replace this with real figures.

### 7. Production deployment (20 to 28 hours)

Set up the live environment on the chosen hosting.

**What will be done**

- A faster model server built for many users at once, replacing the one used in the demo.
- A secure web address (HTTPS) and safe storage of passwords and keys.
- Monitoring and alerts for downtime, slow answers and errors.
- A separate test environment, and automatic deployment of new versions.
- The ability to add a second server when usage grows.

**How we will do it**

- **The setup is written down as scripts**, not done by hand. The test environment is an exact copy of the live one, and a second server is added by running the same scripts.
- **Alerts go to the people who can act**, by email or to a chat channel.
- **Every new version goes to the test environment first** and reaches the live one only after the automatic checks pass. A release can be rolled back to the previous version.

### 8. Chat widget (18 to 24 hours)

A chat window that can be added to any website with one line of code.

**What will be done**

- Answers appear word by word as they are written.
- Works on phones and desktops, and can be styled with your colours and logo.
- Keeps the conversation when the visitor moves between pages.
- Shows source links under answers.
- Limits how many questions one visitor can ask, to prevent abuse.

**How we will do it**

- **One line to paste.** The website owner pastes a short snippet into the site. The chat opens in its own sealed frame, so it cannot clash with the site's design.
- **Only approved websites.** Each website gets its own key, and the widget works only on the approved addresses.
- **Two kinds of visitor.** An anonymous visitor gets a temporary session and answers from public documents only. For logged-in users, the website tells the widget who the user is, using a short piece of code we supply.
- **Appearance from settings.** Colour, logo and greeting are settings, changed without a developer.

The demo requires every user to log in. The estimate covers both a widget for logged-in users and one for anonymous website visitors, who only see public documents. If only one is needed, the estimate drops by about 4 hours.

### 9. Security hardening (16 to 20 hours)

**What will be done**

- Limits on login attempts and on requests per user.
- Password reset by email, and logout.
- Rules for how long conversations are kept, and a way to delete a user's data on request.
- Fixed, known versions of every component.
- A security review of the whole system before launch.

**How we will do it**

- **Counting requests** per user and per network address, with a short block when the limit is passed.
- **Password reset by a one-time link** sent by email, which expires after a short time.
- **An automatic daily clean-up** removes conversations older than the retention period.
- **A review against a standard industry checklist**, plus an automatic scan of every component for known weaknesses. What we find is fixed before launch.

### 10. New web application (28 to 32 hours)

Replace the demo console with a properly designed application for users and administrators. The demo screens were made to show the flow; they have no design, and they are not built for daily use or for thousands of documents.

**What will be done**

- A design for every screen, in your name, logo and colours.
- For users: a polished chat with conversation history, answers that appear as they are written, source links, and clear messages when something fails. It works on phones and desktops.
- For administrators: users, categories and documents.
- Search and filter the document list, and change many documents at once.
- Show when GitBook was last synced and whether it succeeded.
- Let an administrator read a conversation together with the passages each answer was based on.
- Usable with a keyboard and a screen reader.

**How we will do it**

- **Design first.** We make clickable mock-ups of every screen before anything is built, so changes are cheap.
- **Standard building blocks.** We use a widely used web framework and a ready-made set of interface components, so the screens are consistent and quick to change later.
- **The engine stays the same.** The new application talks to the same service as the demo, so how answers are produced does not change. The demo console stays available until the new one replaces it.
- **Delivered screen by screen** to the test environment, so progress is visible during the work and not only at the end.

### 11. Speed of indexing and answers (20 to 24 hours)

Items 6 and 7 provide the right hardware. This item makes the software use it well.

**What will be done**

Loading documents (indexing):

- Process many pages at once instead of one after another, so a full load of a large knowledge base no longer takes hours.
- When a page changes, process only the parts of it that changed.
- Run large loads in the background with a progress display, so an upload or a GitBook sync does not make anyone wait, and a load that is interrupted continues where it stopped.

Answering questions:

- Keep the model loaded and ready, so the first question after a quiet period is not slow.
- Send the model less text for each question: shorter passages, and a summary of long conversations instead of every earlier message.
- Reuse work that repeats from one question to the next instead of doing it again.

**How we will do it**

- **Measure first.** We time each step of an answer (finding the passages, the first word, the full answer) and each step of a document load.
- **Fix the slowest step, then measure again.** We repeat this until the targets are met, and do not spend time on steps that are already fast.
- **Targets set** once the sizing in item 6 shows what the hardware can do.
- **The timings stay visible** in the monitoring from item 7, so a later slowdown is noticed.

### 12. Testing and launch support (24 to 32 hours)

**What will be done**

- A full test of the system by our team, and fixes for what it finds.
- A load test at the expected number of users.
- Support during the first week after launch.

**How we will do it**

- **A test round by our team** that goes through every screen and every scorecard question as a user and as an administrator. What it finds goes into one list and is fixed in order of importance.
- **Simulated users** at the expected busiest hour, using the scorecard questions, to confirm the speed targets hold.
- **A go-live checklist and a way back.** We work through a written checklist before launch, and can return to the previous version if something goes wrong.
- **A short daily check-in** during the first week to review alerts and feedback.

### 13. Documentation and handover (8 hours)

**What will be done**

- A guide for administrators: users, categories, documents.
- A technical guide: deployment and what to do when something fails.

**How we will do it**

- **Short written guides with screenshots**, one for administrators and one for the technical team.

## Assumptions

- Documents are in English. Other languages may need a different model and more testing.
- GitBook is the main source of documents.
- Hosting is rented from a provider. Buying and installing our own hardware is not included.
