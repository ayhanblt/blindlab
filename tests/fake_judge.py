"""Hakem deneylerinin ortak parçaları: iki kol, sahte ajanlar ve kota harcamayan hakemler."""

from blindlab.core.results import load_results

ARMS = """
[[arms]]
id = "gizlikol-bir"
agent = "sahte"
model = "gizlimodel-bir"
files = "arms/bir"
description = "gizliaciklama"
prompt_after = "gizliek"

[[arms]]
id = "gizlikol-iki"
agent = "sahte"
model = "gizlimodel-iki"

"""
JUDGE = '[judge]\nagent = "hakem"\nmodel = "hm"\n'
USED = (
    '{"type":"turn.completed","usage":'
    '{"input_tokens":1000000,"cached_input_tokens":0,"output_tokens":0}}'
)
SAY = r"""
say() { printf '{"type":"item.completed","item":{"type":"agent_message","text":"%s"}}\n' "$1"; }
karar() { say '{\"winner\": \"'"$1"'\", \"reason\": \"neden\"}'; }
"""
# Hep ilk gösterileni seçen, sıraya göre taraflı hakem.
ALWAYS_FIRST = SAY + "cat > /dev/null; karar A"
# Uzun teslimi seçer.
LONGER = (
    SAY
    + """
cat > /dev/null
a=$(cat A/delivery/cevap | wc -c); b=$(cat B/delivery/cevap | wc -c)
if [ "$a" -gt "$b" ]; then karar A; elif [ "$b" -gt "$a" ]; then karar B; else karar tie; fi
"""
)
SAME = "cat > /dev/null; echo ayni > cevap"
BY_ARM = """
case "$(cat)" in *gizliek*) uzun=1 ;; *) uzun= ;; esac
echo tamam > cevap; [ -z "$uzun" ] || echo fazlasi >> cevap
"""


def setup(folder, judge, agent=SAME, section=JUDGE, repeats=1, tasks=("g1",)):
    folder.experiment(ARMS + section, repeats=repeats)
    folder.write("arms/bir/KURALLAR.md", "gizlikural")
    folder.agent(agent, "sahte", "{model}")
    folder.agent(f"{judge}\necho '{USED}'", "hakem", "{model}", extra='output = "codex"\n')
    folder.write("prices.toml", '"hm" = { input = 2, cached_input = 0, output = 0 }')
    for task in tasks:
        folder.task(task, prompt=f"görev {task}")


def comparisons(folder):
    return load_results(folder.results).comparisons


def asks(folder):
    return sorted((folder.results / "_judge").glob("*/*/*/r*/attempt-*"))


def rows(capsys):
    shown = capsys.readouterr().out
    lines = [line.split("  ", 1) for line in shown.splitlines() if "  " in line.strip()]
    return shown, {title: value.split() for title, value in lines if title}
