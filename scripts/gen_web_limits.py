r"""Write web/src/limits.generated.json from config/limits.yaml and config/gates.yaml (caps for the budget meters, gate size).
Run after you change either yaml:  python scripts\gen_web_limits.py   (the output holds no secrets and is committed)."""
import json
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]


def main() -> None:
    lim = yaml.safe_load((ROOT / "config" / "limits.yaml").read_text(encoding="utf-8"))
    gates = yaml.safe_load((ROOT / "config" / "gates.yaml").read_text(encoding="utf-8"))
    providers = {}
    for name, cfg in (lim.get("odds") or {}).items():
        providers[name] = {"daily": cfg.get("our_daily_cap"), "monthly": cfg.get("our_monthly_cap")}
    if "hoopsapi" in lim:
        providers["hoopsapi"] = {"daily": lim["hoopsapi"].get("our_daily_cap"), "monthly": lim["hoopsapi"].get("our_monthly_cap")}
    out = {"providers": providers, "gate_min_graded": gates.get("gate_min_graded"),
           "real_money_min_graded": gates.get("real_money_min_graded"), "verified_on": str(lim.get("verified_on"))}
    target = ROOT / "web" / "src" / "limits.generated.json"
    target.write_text(json.dumps(out, indent=2) + "\n", encoding="utf-8")
    print(f"wrote {target.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
