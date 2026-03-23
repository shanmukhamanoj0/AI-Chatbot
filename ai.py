import os
import datetime
from typing import List

try:
    import openai
except Exception:
    openai = None

try:
    import wikipedia
except Exception:
    wikipedia = None

try:
    import pyjokes
except Exception:
    pyjokes = None

OPENAI_KEY = os.getenv("OPENAI_API_KEY")
MODEL = os.getenv("LLM_MODEL") or "gpt-4o-mini"

def _rule_reply(message: str) -> str:
    m = message.lower()
    if any(g in m for g in ["hi", "hello", "hey", "namaste"]):
        return "Hello! I'm your assistant — ask me anything."
    if "time" in m:
        return f"The current time is {datetime.datetime.now().strftime('%I:%M %p')}."
    if "date" in m:
        return f"Today's date is {datetime.date.today().isoformat()}."
    if "joke" in m:
        return pyjokes.get_joke() if pyjokes else "Why do programmers prefer dark mode? Because light attracts bugs."
    return "Sorry — I didn't understand exactly. Try rephrasing or ask 'help'."

def _wiki_link(query: str) -> str:
    if wikipedia is None:
        return ""
    try:
        page = wikipedia.page(query, auto_suggest=True)
        return f"\n\nMore info: {page.url}"
    except Exception:
        try:
            s = wikipedia.search(query)
            if s:
                p = wikipedia.page(s[0])
                return f"\n\nMore info: {p.url}"
        except Exception:
            return ""
    return ""

def generate_reply(message: str, history: List[dict] = None) -> str:
    history = history or []
    info_triggers = ["who is", "what is", "tell me about", "explain", "define"]

    # Use OpenAI if available
    if openai is not None and OPENAI_KEY:
        openai.api_key = OPENAI_KEY
        system = {"role": "system", "content": "You are a helpful, concise assistant. Provide sources or suggest further reading when helpful."}
        messages = [system] + (history[-8:] if history else []) + [{"role": "user", "content": message}]
        try:
            resp = openai.ChatCompletion.create(
                model=MODEL,
                messages=messages,
                max_tokens=512,
                temperature=0.2,
            )
            text = resp.choices[0].message.get("content", "").strip()
            if any(t in message.lower() for t in info_triggers) and wikipedia:
                link = _wiki_link(message)
                if link:
                    text += link
            return text or "No answer."
        except Exception:
            return f"(LLM error) {_rule_reply(message)}"
    # Fallback:
    reply = _rule_reply(message)
    if any(t in message.lower() for t in info_triggers) and wikipedia:
        link = _wiki_link(message)
        if link:
            reply += link
    return reply
