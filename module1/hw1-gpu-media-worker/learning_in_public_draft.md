# Learning in Public — Module 1 HW1 (numbers filled, 2026-11-27)

Completed Module 1 of Production AI Agents for Generative Media!
I ran Z-Image-Turbo on my own Tiiny Pocket (23 NPU units) — zero cloud spend — and
generated this holiday card series: 10 cards starring the same little red fox with
spectacles and a green scarf, plus 10 matching voice greetings from VoxCPM2.

It takes ~49.8 s to generate one card (median of 10, first call 56.3 s warm).
VoxCPM2 does a spoken greeting in ~2.9 s (median of 10).
At 1000 assets, one costs about $0.005 on a comparable per-call API
(Z-Image-Turbo: $0.005/megapixel on fal.ai ≈ $0.0052 per 1024×1024 image;
$0.0025 on Replicate) — on my box the real cost is ~49.8 s of NPU time per card,
and the Pocket lane runs in parallel with my LLM, so the agent never goes offline.

The idea: a holiday card series with a recurring character — the course's
"consistent media" problem, solved with a fixed seed and one character description.
Same seed + same prompt = byte-identical images (verified by SHA-256).

My code: https://e3bef03c.warpen09.olares.com/hungworks/production-ai-agents-media
@DataTalksClub @Nebius
