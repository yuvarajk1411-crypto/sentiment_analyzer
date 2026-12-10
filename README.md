# NuancePulse — Explainable, Local-First Sentiment Analyzer

A full-stack sentiment analysis web application built with **FastAPI** and a zero-dependency **HTML/CSS/JS** dashboard, engineered to address the 12 core limitations of typical sentiment analyzer websites.

## How Every Common Con Is Tackled

1. **Sarcasm & Irony:** Structural irony detection (`"oh great..."`, scare quotes, positive verb + failure event) plus emoji-text conflict (`🙃`, `🙄`, `🤡`) overrides surface positivity and labels it `Negative (Sarcastic)`.
2. **Domain Sensitivity:** Context selector (`General`, `Software`, `E-Commerce`, `Finance`, `Entertainment`, `Healthcare`) dynamically adjusts word polarity (e.g., `"unpredictable"` is positive for Entertainment, negative for Software/Finance; `"negative"` test result is positive in Healthcare).
3. **Negation & Mixed Sentiment:** Clause splitting on contrast conjunctions (`but`, `however`, `though`), negation scope tracking, litotes (`"not bad"`), and explicit **Mixed** detection instead of averaging conflicting clauses to zero.
4. **Slang, Emojis & Multilingual/Code-Mixed:** Built-in lexicons for internet slang (`slaps`, `mid`, `sus`, `goat`, `no cap`), emojis/emoticons, and code-mixed phrases (Hinglish `paisa vasool`, `bakwas`, `mast`, plus Spanish, French, German, Portuguese).
5. **Neutral vs. Objective Confusion:** Separates polarity from **Subjectivity vs. Objectivity**, identifying factual statements as `Objective / Factual`.
6. **Latency & Cold Starts:** Deterministic hybrid engine executes locally in milliseconds with zero GPU requirements and zero serverless cold starts.
7. **512-Token Truncation:** Semantic chunking processes arbitrary-length documents in full and plots a **Document Sentiment Arc** across sections.
8. **Overly Simplistic Labels (ABSA):** Extracts and scores 7 distinct aspects (`Price & Value`, `Performance & Speed`, `UI & Usability`, `Customer Support`, `Quality & Reliability`, `Delivery & Logistics`, `Security & Privacy`).
9. **Lack of Explainability:** Token- and phrase-level spans highlight exactly which words drove the score, with interactive hover/click weight and reasoning inspection.
10. **Noisy Web Data & Bots:** Strips HTML tags/entities, URLs, and `@mentions`, normalizes elongated spellings (`amaaaazing`), deduplicates rows, and filters promotional/bot spam in batch mode.
11. **Privacy & Compliance:** Runs 100% locally with ephemeral in-memory processing and automatic **PII Redaction** (emails, phones, cards, IPs).
12. **Brittle API Scraping:** Supports multi-line batch paste, `.csv` / `.tsv` / `.json` / `.txt` file upload, and one-click CSV/JSON telemetry export.

## Running Locally

```powershell
python -m uvicorn app.server:app --host 127.0.0.1 --port 8000
```

Then open `http://127.0.0.1:8000` in your browser.

## Running Tests

```powershell
python -m unittest discover -s tests -v
```
