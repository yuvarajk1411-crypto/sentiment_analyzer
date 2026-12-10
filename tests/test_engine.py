import unittest
from fastapi.testclient import TestClient

from app.engine import analyze_batch, analyze_text, parse_uploaded_batch
from app.server import app


class TestSentimentEngineMitigations(unittest.TestCase):
    def test_sarcasm_detection_overrides_positive_words(self):
        res = analyze_text(
            "Oh great, the app crashed again right before I saved my work 🙃 Literally \"amazing\" reliability!!",
            domain="software",
        )
        self.assertTrue(res["sarcasm_detected"])
        self.assertLess(res["polarity"], 0.0)
        self.assertEqual(res["label"], "Negative (Sarcastic)")
        self.assertGreater(len(res["sarcasm_cues"]), 0)

    def test_domain_context_shifts_polarity(self):
        text = "The plot was completely unpredictable and addictive."
        ent = analyze_text(text, domain="entertainment")
        sw = analyze_text("The service was completely unpredictable.", domain="software")
        self.assertGreater(ent["polarity"], 0.2)
        self.assertLess(sw["polarity"], -0.2)

    def test_healthcare_negative_result_is_positive(self):
        res = analyze_text("The biopsy test came back negative and the patient is stable.", domain="healthcare")
        self.assertGreater(res["polarity"], 0.2)
        self.assertEqual(res["label"], "Positive")

    def test_negation_and_litotes(self):
        neg = analyze_text("The product is not good and I don't recommend it.")
        self.assertLess(neg["polarity"], -0.2)

        litotes = analyze_text("Honestly, not bad at all.")
        self.assertGreater(litotes["polarity"], 0.0)

    def test_mixed_sentiment_and_aspect_breakdown(self):
        res = analyze_text(
            "The build quality is super solid and shipping was fast, however the price is overpriced and customer support ignored my ticket.",
            domain="ecommerce",
        )
        self.assertTrue(res["is_mixed"] or len(res["aspects"]) >= 3)
        self.assertIn("Price & Value", res["aspects"])
        self.assertIn("Customer Support", res["aspects"])
        self.assertLess(res["aspects"]["Price & Value"]["score"], 0.0)
        self.assertLess(res["aspects"]["Customer Support"]["score"], 0.0)

    def test_slang_emojis_and_multilingual_hinglish(self):
        res = analyze_text("Yo this update genuinely slaps 🔥 totally paisa vasool and mast UI, zero bakwas, no cap 💯")
        self.assertGreater(res["polarity"], 0.2)
        self.assertIn("hi-en", res["languages"])
        self.assertIn("en", res["languages"])

    def test_objective_fact_separated_from_opinion(self):
        res = analyze_text("Version 2.4 was released on Tuesday. The package weighs 450 grams and contains 12 components.")
        self.assertEqual(res["label"], "Neutral")
        self.assertEqual(res["objectivity_label"], "Objective / Factual")
        self.assertLess(res["subjectivity"], 0.25)

    def test_long_document_chunked_without_truncation(self):
        long_text = ("This software is fast and reliable. " * 90) + ("However the billing support is terrible and broken. " * 90)
        res = analyze_text(long_text, domain="software")
        self.assertGreater(res["chunk_count"], 2)
        self.assertGreater(res["word_count"], 900)
        self.assertEqual(len(res["chunks"]), res["chunk_count"])

    def test_noise_cleaning_elongation_and_pii_redaction(self):
        raw = "<p>Amaaaazing product!! Email me at john.doe@example.com or call 555-123-4567 https://spam.test</p>"
        res = analyze_text(raw, clean_noise=True, redact_pii=True)
        self.assertNotIn("<p>", res["cleaned_text"])
        self.assertNotIn("john.doe@example.com", res["cleaned_text"])
        self.assertIn("[REDACTED_EMAIL]", res["cleaned_text"])
        self.assertIn("[REDACTED_PHONE]", res["cleaned_text"])
        self.assertGreater(res["hygiene"]["total_pii_redacted"], 0)
        self.assertGreater(res["polarity"], 0.2)

    def test_explainability_spans_align_with_cleaned_text(self):
        res = analyze_text("Great interface, terrible battery.")
        cleaned = res["cleaned_text"]
        self.assertGreaterEqual(len(res["contributions"]), 2)
        for c in res["contributions"]:
            self.assertEqual(cleaned[c["start"]:c["end"]], c["text"])

    def test_batch_dedup_and_spam_filter(self):
        rows = [
            "Amazing product, fast shipping!",
            "Amazing product, fast shipping!",  # duplicate
            "BUY NOW FREE CRYPTO CLICK HERE https://a.test https://b.test",  # spam
            "Customer support was rude and slow.",
        ]
        res = analyze_batch(rows, deduplicate=True, filter_spam=True)
        self.assertEqual(res["summary"]["skipped_duplicates"], 1)
        self.assertEqual(res["summary"]["flagged_spam"], 1)
        self.assertEqual(res["summary"]["analyzed_count"], 2)

    def test_csv_upload_parser(self):
        csv_bytes = b"id,review\n1,\"Great quality and fast\"\n2,\"Awful support\"\n"
        texts = parse_uploaded_batch("reviews.csv", csv_bytes)
        self.assertEqual(texts, ["Great quality and fast", "Awful support"])


class TestServerAPI(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.client = TestClient(app)

    def test_health_and_samples(self):
        h = self.client.get("/api/health")
        self.assertEqual(h.status_code, 200)
        self.assertEqual(h.json()["status"], "ok")

        s = self.client.get("/api/samples")
        self.assertEqual(s.status_code, 200)
        self.assertGreaterEqual(len(s.json()["samples"]), 5)

    def test_index_serves_html(self):
        r = self.client.get("/")
        self.assertEqual(r.status_code, 200)
        self.assertIn("NuancePulse", r.text)

        p = self.client.get("/presentation")
        self.assertEqual(p.status_code, 200)
        self.assertIn("Hackathon Presentation", p.text)

        l = self.client.get("/login")
        self.assertEqual(l.status_code, 200)
        self.assertIn("Log In", l.text)

        su = self.client.get("/signup")
        self.assertEqual(su.status_code, 200)
        self.assertIn("Create your account", su.text)

        cfg = self.client.get("/api/config")
        self.assertEqual(cfg.status_code, 200)
        cfg_json = cfg.json()
        self.assertTrue(cfg_json["supabaseUrl"].startswith("https://"))
        self.assertTrue(cfg_json["supabasePublishableKey"].startswith("sb_publishable_"))
        self.assertNotIn("service_role", cfg.text)
        self.assertNotIn("sb_secret_", cfg.text)

    def test_analyze_and_batch_endpoints(self):
        r = self.client.post("/api/analyze", json={"text": "Not bad at all!", "domain": "general"})
        self.assertEqual(r.status_code, 200)
        self.assertGreater(r.json()["polarity"], 0)

        b = self.client.post("/api/batch", json={"texts": ["Love it!", "Hate it!"]})
        self.assertEqual(b.status_code, 200)
        self.assertEqual(b.json()["summary"]["analyzed_count"], 2)


if __name__ == "__main__":
    unittest.main()
