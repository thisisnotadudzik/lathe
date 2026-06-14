"""lathe arena — quick one-turn benchmark across all local GGUF models.

For now: no CLI options.
- Scans /Volumes/models/gguf for *.gguf
- Prompts once for the "initial sentence" (the test player input)
- Each model does exactly one generation (as narrator) responding to it.
- Times only the generate() call (response time).
- Outputs a self-contained arena.html with a nice CSS-styled table.
- Includes a "Review" column (yellow editable cells) for your notes/ratings.
- Also prints a compact markdown summary to stdout.

This lets us compare models head-to-head on the exact same prompt before deciding on the game loop after turn 1.
"""

from __future__ import annotations

import glob
import os
import re
import time
from html import escape

from .llm import LlamaCppClient, GenerationParams


def run_arena() -> None:
    gguf_dir = "/Volumes/models/gguf"
    all_models = sorted(glob.glob(os.path.join(gguf_dir, "*.gguf")))
    # Only Stheno models for this arena run (per user request)
    model_paths = [m for m in all_models if "stheno" in os.path.basename(m).lower()]
    # This will include all your Stheno variants: Q4_K_M, Q6_K, IQ4_XS, Q2_K, IQ2_M etc.

    if not model_paths:
        print(f"No .gguf files found in {gguf_dir}")
        print("Run ./download-ggufs.sh first (or put some models there).")
        return

    print(f"Lathe Arena — {len(model_paths)} models from {gguf_dir}")
    print("Each model will respond to the SAME initial sentence (one turn only).\n")

    sentence = input("Enter the initial sentence / player action:\n> ").strip()
    if not sentence:
        sentence = "You examine the strange object in your hands."

    print(f"\nTest sentence: {sentence}\n")

    # Standard narrator-style prompt so responses are comparable
    system = (
        "You are the narrator of an original story. "
        "The player just said or did the following. "
        "Write 1-3 vivid sentences in second person ('You...') that respond directly and advance the situation. "
        "Be specific and concrete. No meta commentary."
    )

    out_file = "arena.html"
    previous_reviews: dict[str, str] = {}
    if os.path.exists(out_file):
        try:
            with open(out_file, encoding="utf-8") as f:
                previous_reviews = _extract_reviews(f.read())
        except Exception:
            pass

    results: list[dict] = []

    # Write initial skeleton immediately so the file exists and can be inspected live
    _write_html(out_file, [], sentence, previous_reviews, live=True)

    for mpath in model_paths:
        name = os.path.basename(mpath)
        print(f"→ {name} ...", end=" ", flush=True)

        try:
            t_load = time.time()
            client = LlamaCppClient(model_path=mpath, n_ctx=4096)
            load_s = time.time() - t_load

            p = GenerationParams(
                temperature=0.92,
                top_p=0.92,
                max_tokens=280,
                repeat_penalty=1.06,
                top_k=64,
            )

            t_gen = time.time()
            response = client.generate(system, sentence, p)
            gen_ms = int((time.time() - t_gen) * 1000)

            print(f"{gen_ms} ms (load {load_s:.1f}s)")

            results.append({
                "model": name,
                "response": response.strip(),
                "time_ms": gen_ms,
                "load_s": round(load_s, 1),
            })

        except Exception as e:
            print(f"FAILED: {e}")
            results.append({
                "model": name,
                "response": f"ERROR: {e}",
                "time_ms": 0,
                "load_s": 0.0,
            })

        # Re-extract reviews from disk (in case user edited the file while we were running)
        if os.path.exists(out_file):
            try:
                with open(out_file, encoding="utf-8") as f:
                    previous_reviews.update(_extract_reviews(f.read()))
            except Exception:
                pass

        # Log results into the HTML *as we go* so you can periodically open/refresh arena.html
        # and start filling the Review column while the rest of the models finish.
        _write_html(out_file, results, sentence, previous_reviews, live=True)

    # Final write (without the "live" banner)
    _write_html(out_file, results, sentence, previous_reviews, live=False)

    print(f"\nFinal results in {out_file} (open or refresh in browser).")
    print("Yellow 'Review' cells are contenteditable — edit them in the browser or source and save; we try to preserve them across updates.")

    _print_markdown(results)


def _build_html(results: list[dict], sentence: str) -> str:
    css = """
:root { --bg:#f7f7f7; --card:#fff; --border:#e0e0e0; --accent:#f1e7c4; }
body { font-family: system-ui, -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif; margin: 2rem; background: var(--bg); color:#222; line-height:1.5; }
h1 { margin-bottom: .25rem; }
.meta { color:#555; margin-bottom: 1.5rem; }
table { width:100%; border-collapse: collapse; background: var(--card); box-shadow: 0 1px 3px rgba(0,0,0,.05); }
th, td { border: 1px solid var(--border); padding: .6rem .75rem; text-align: left; vertical-align: top; }
th { background:#f0f0f0; font-weight:600; }
.model-col { font-family: ui-monospace, monospace; font-size:.9rem; white-space:nowrap; font-weight:600; }
.response-col { font-size:.95rem; }
.time-col { white-space:nowrap; text-align:right; font-variant-numeric: tabular-nums; }
.review-col { background: var(--accent); min-width: 18rem; }
.review-col:empty::after { content: "(click to type your review)"; color:#888; font-size:.85rem; }
pre { white-space: pre-wrap; margin:0; font-family: inherit; }
.footer { margin-top: 1.5rem; font-size:.85rem; color:#666; }
"""

    rows_html = ""
    for r in results:
        safe_resp = escape(r["response"])
        rows_html += f"""
<tr>
  <td class="model-col">{escape(r['model'])}</td>
  <td class="response-col"><pre>{safe_resp}</pre></td>
  <td class="time-col">{r['time_ms']} ms<br><small>load {r['load_s']}s</small></td>
  <td class="review-col" contenteditable="true" spellcheck="false"></td>
</tr>
"""

    return f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<title>Lathe Arena • Model Comparison</title>
<style>{css}</style>
</head>
<body>
<h1>Lathe Arena</h1>
<div class="meta">
  <strong>Initial sentence:</strong> {escape(sentence)}<br>
  One generation per model (narrator-style response). Times are pure generation (after load).
</div>

<table>
  <thead>
    <tr>
      <th>Model</th>
      <th>Response</th>
      <th>Time</th>
      <th>Review (edit &amp; save this file)</th>
    </tr>
  </thead>
  <tbody>
    {rows_html}
  </tbody>
</table>

<div class="footer">
  Edit the yellow cells above to record your thoughts (the changes persist when you save the .html).<br>
  Run <code>lathe arena</code> again to refresh with the same or a new sentence.
</div>
</body>
</html>
"""


def _extract_reviews(html_text: str) -> dict[str, str]:
    """Pull any non-placeholder review text out of a previous version of the HTML so
    user edits are not lost when we rewrite the file after the next model finishes.
    """
    reviews: dict[str, str] = {}
    pattern = r'class="model-col">([^<]+)</td>.*?class="review-col"[^>]*>(.*?)</td>'
    for match in re.finditer(pattern, html_text, re.DOTALL):
        model = match.group(1).strip()
        content = match.group(2).strip()
        if content and not content.startswith("(click to type"):
            reviews[model] = content
    return reviews


def _write_html(out_file: str, results: list[dict], sentence: str, previous_reviews: dict[str, str], live: bool = False) -> None:
    """Build (or incrementally rewrite) the self-contained HTML report."""
    css = """
:root { --bg:#f7f7f7; --card:#fff; --border:#e0e0e0; --accent:#f1e7c4; }
body { font-family: system-ui, -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif; margin: 2rem; background: var(--bg); color:#222; line-height:1.5; }
h1 { margin-bottom: .25rem; }
.meta { color:#555; margin-bottom: 1.5rem; }
table { width:100%; border-collapse: collapse; background: var(--card); box-shadow: 0 1px 3px rgba(0,0,0,.05); }
th, td { border: 1px solid var(--border); padding: .6rem .75rem; text-align: left; vertical-align: top; }
th { background:#f0f0f0; font-weight:600; }
.model-col { font-family: ui-monospace, monospace; font-size:.9rem; white-space:nowrap; font-weight:600; }
.response-col { font-size:.95rem; }
.time-col { white-space:nowrap; text-align:right; font-variant-numeric: tabular-nums; }
.review-col { background: var(--accent); min-width: 18rem; }
.review-col:empty::after { content: "(click to type your review / rating)"; color:#888; font-size:.85rem; }
pre { white-space: pre-wrap; margin:0; font-family: inherit; }
.footer { margin-top: 1.5rem; font-size:.85rem; color:#666; }
"""

    rows_html = ""
    for r in results:
        safe_resp = escape(r["response"])
        review_text = previous_reviews.get(r["model"], "")
        review_html = escape(review_text) if review_text else ""
        rows_html += f"""
<tr>
  <td class="model-col">{escape(r['model'])}</td>
  <td class="response-col"><pre>{safe_resp}</pre></td>
  <td class="time-col">{r['time_ms']} ms<br><small>load {r['load_s']}s</small></td>
  <td class="review-col" contenteditable="true" spellcheck="false">{review_html}</td>
</tr>
"""

    live_note = '<div style="color:#c00;font-weight:600">LIVE — refreshing this file as models complete. Reload the tab to see new rows.</div>' if live else ''

    html = f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<title>Lathe Arena • Model Comparison</title>
<style>{css}</style>
</head>
<body>
<h1>Lathe Arena</h1>
<div class="meta">
  <strong>Initial sentence:</strong> {escape(sentence)}<br>
  One generation per model (narrator-style response). Times are pure generation (after load).{live_note}
</div>

<table>
  <thead>
    <tr>
      <th>Model</th>
      <th>Response</th>
      <th>Time</th>
      <th>Review (edit &amp; save this file)</th>
    </tr>
  </thead>
  <tbody>
    {rows_html}
  </tbody>
</table>

<div class="footer">
  Results are appended live as each model finishes — open arena.html in a browser and reload the tab occasionally.<br>
  Click any yellow review cell to type (in-browser editing or edit the .html source directly). Your text is preserved on subsequent updates.
</div>
</body>
</html>
"""
    with open(out_file, "w", encoding="utf-8") as f:
        f.write(html)


def _print_markdown(results: list[dict]) -> None:
    print("\n## Markdown summary (for quick copy)\n")
    print("| Model | Time (ms) | Response (truncated) |")
    print("|-------|-----------|----------------------|")
    for r in results:
        short = r["response"].replace("\n", " ").strip()
        if len(short) > 80:
            short = short[:77] + "..."
        short = short.replace("|", "\\|")
        print(f"| {r['model']} | {r['time_ms']} | {short} |")
    print("\n(See arena.html for full responses + editable review column. It updates as each model finishes.)")


if __name__ == "__main__":
    run_arena()
