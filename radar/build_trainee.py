"""يبني صفحة المتدربات docs/marathon.html من docs/index.html: بدون «فرص الأسهم»، والدخول بموافقة."""
from pathlib import Path
D = Path(__file__).resolve().parent.parent / 'docs'
s = (D / 'index.html').read_text()
s = s.replace("const GATE_MODE = 'owner'", "const GATE_MODE = 'trainee'", 1)
s = s.replace('<a href="#stocks" id="t-stocks" class="on">📈 فرص الأسهم</a>', '', 1)
s = s.replace("|| 'stocks';", "|| 'mine';", 1)
s = s.replace('<main id="p-stocks"', '<main id="p-stocks" data-off="1" style="display:none!important"', 1)
s = s.replace("['stocks', 'leaders', 'mine', 'plan', 'gold', 'out']", "['leaders', 'mine', 'plan', 'gold', 'out']")
s = s.replace('<button id="adm-btn" aria-label="دخول المتدربات" title="دخول المتدربات">🔑</button>', '', 1)
(D / 'marathon.html').write_text(s)
print('marathon.html built')
