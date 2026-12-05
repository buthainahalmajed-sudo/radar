"""يرسل ملخص «أفضل فرص الأسبوع» من docs/picks.json إلى تيليجرام."""
import json, os, urllib.request, urllib.parse
from pathlib import Path

p = json.loads((Path(__file__).resolve().parent.parent / 'docs' / 'picks.json').read_text())
lines = [f"🧭 أفضل فرص الأسبوع ({p.get('week', '')})"]
for i, x in enumerate(p.get('picks', []), 1):
    lines.append(f"\n{i}) {x['title']} [{x.get('cat', '')}]\n{x.get('summary', '')}\nالترخيص: {x.get('license', '—')}")
lines.append('\nالتفاصيل في الصفحة: https://buthainahalmajed-sudo.github.io/radar/#out')
msg = '\n'.join(lines)[:4000]
tok, chat = os.getenv('TG_TOKEN'), os.getenv('TG_CHAT')
if tok and chat:
    urllib.request.urlopen(f'https://api.telegram.org/bot{tok}/sendMessage',
                           urllib.parse.urlencode({'chat_id': chat, 'text': msg, 'disable_web_page_preview': 'true'}).encode(), timeout=20)
print(msg)
