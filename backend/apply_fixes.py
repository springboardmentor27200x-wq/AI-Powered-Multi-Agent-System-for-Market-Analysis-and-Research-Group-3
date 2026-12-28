import re
import shutil
from pathlib import Path

path = Path(__file__).with_name("multi_agent_graph.py")
text = path.read_text(encoding="utf-8")

if 'update["risk"]' in text:
    print("Conflict fix already applied.")
else:
    pattern = r'(    unique_conflicts = list\(dict\.fromkeys\(conflicts\)\)\n.*?\n)    return \{"conflicts": unique_conflicts, "execution_trace": trace\}\n'
    new_tail = (
        '    update = {"conflicts": unique_conflicts, "execution_trace": trace}\n'
        '    if risk.get("status") == "success":\n'
        '        update["risk"] = {**risk, "conflicts": unique_conflicts,\n'
        '                          "summary": f"Overall risk assessed as {risk_label}; {len(unique_conflicts)} conflicting finding(s)."}\n'
        '    return update\n'
    )
    shutil.copy(path, path.with_suffix(".py.bak"))
    text, count = re.subn(pattern, lambda m: m.group(1) + new_tail, text, flags=re.S)
    print("Conflict fix applied." if count else "Conflict fix NOT applied: code did not match.")

old_except = '        except Exception:\n            ai_summary = ""\n'
if old_except in text:
    text = text.replace(old_except, '        except Exception as exc:\n            print(f"Gemini summary failed: {exc}")\n            ai_summary = ""\n')
    print("Gemini error logging added.")

if '"gemini-2.5-flash"' in text:
    text = text.replace('"gemini-2.5-flash"', '"gemini-3.5-flash-lite"')
    print("Gemini model updated.")

path.write_text(text, encoding="utf-8")
