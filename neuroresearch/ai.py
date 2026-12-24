"""AI abstract screening and research-idea generation."""
import requests
from .config import AI_MODE, OPENAI_API_KEY, OPENAI_MODEL, OPENAI_BASE_URL, OLLAMA_BASE_URL, OLLAMA_MODEL

SYSTEM = '''You are a cautious academic research assistant specializing in neuroscience and clinical neurology.
Use only information in the supplied title/abstract. Never invent results, sample sizes, p-values, citations, or journal metrics.
Clearly distinguish what the abstract states from your interpretation. If information is absent, say "Not reported in abstract".
Assess whether a paper merits full-text screening, not whether it is guaranteed publishable or Q1.
Return concise, structured output with these headings:
SUMMARY, CONCLUSION, STUDY DESIGN, STRENGTHS, LIMITATIONS, SCREENING VERDICT.
For screening verdict use: Prioritize / Consider / Low priority, and explain why. Mention that abstract-only assessment is preliminary.'''


def _prompt(article):
    return (
        f"Title: {article.get('title', '')}\nJournal: {article.get('journal', '')}"
        f"\nDate: {article.get('pubdate', '')}\nAbstract:\n{article.get('abstract') or 'No abstract available'}"
    )


def _cloud(prompt):
    from openai import OpenAI
    client = OpenAI(api_key=OPENAI_API_KEY, base_url=OPENAI_BASE_URL)
    response = client.chat.completions.create(
        model=OPENAI_MODEL, temperature=0.2,
        messages=[{"role": "system", "content": SYSTEM}, {"role": "user", "content": prompt}],
    )
    return response.choices[0].message.content or "No analysis text returned by the AI provider."


def _local(prompt):
    response = requests.post(
        f"{OLLAMA_BASE_URL}/api/chat",
        json={"model": OLLAMA_MODEL, "stream": False,
              "messages": [{"role": "system", "content": SYSTEM}, {"role": "user", "content": prompt}]},
        timeout=(10, 240),
    )
    response.raise_for_status()
    return response.json().get("message", {}).get("content", "No analysis text returned by Ollama.")


def analyze(article):
    prompt = _prompt(article)
    mode = AI_MODE
    errors = []
    if mode == "off":
        raise RuntimeError("AI is disabled. Change AI_MODE in the .env file.")
    if mode in ("hybrid", "cloud"):
        if OPENAI_API_KEY:
            try:
                return _cloud(prompt)
            except Exception as exc:
                errors.append(f"Cloud AI: {exc}")
        elif mode == "cloud":
            errors.append("Cloud AI: OPENAI_API_KEY is not configured.")
    if mode in ("hybrid", "local"):
        try:
            return _local(prompt)
        except Exception as exc:
            errors.append(f"Local AI: {exc}")
    raise RuntimeError("No AI backend available. Configure an OpenAI API key or start Ollama. " + " | ".join(errors))


def generate_ideas(articles, research_interest="neuroscience and neurology"):
    if not articles:
        raise ValueError("Save or fetch articles first.")
    corpus = "\n\n".join(
        f"TITLE: {article.get('title', '')}\nABSTRACT: {(article.get('abstract') or '')[:2200]}"
        for article in articles[:12]
    )
    prompt = f'''Based only on this small set of abstracts and the stated interest ({research_interest}), propose 5 research ideas.
For each: working title, focused research question, hypothesis, research gap (label as tentative), suitable study design, key outcomes, feasibility, and what literature search is needed to validate novelty.
Do not claim an idea is novel without a systematic search. Distinguish review/meta-analysis ideas from primary studies.

SOURCE ABSTRACTS:
{corpus}'''
    if AI_MODE == "off":
        raise RuntimeError("AI is disabled. Change AI_MODE in the .env file.")
    if AI_MODE in ("hybrid", "cloud") and OPENAI_API_KEY:
        try:
            from openai import OpenAI
            client = OpenAI(api_key=OPENAI_API_KEY, base_url=OPENAI_BASE_URL)
            response = client.chat.completions.create(
                model=OPENAI_MODEL, temperature=0.4,
                messages=[
                    {"role": "system", "content": "You are a rigorous neuroscience research mentor. Avoid fabricated citations."},
                    {"role": "user", "content": prompt},
                ],
            )
            return response.choices[0].message.content or "No ideas returned by the AI provider."
        except Exception:
            if AI_MODE == "cloud":
                raise
    elif AI_MODE == "cloud":
        raise RuntimeError("Cloud AI is selected but OPENAI_API_KEY is not configured.")
    return _local(prompt)
