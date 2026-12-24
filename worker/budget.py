"""One order's budget (G8.5): its fusion calls and detector scans, counted in
<job>/budget.json. When one runs out the order pauses and the operator decides: Retry
gives it a fresh budget (queue.fresh), or the order is refunded."""
import json
from pathlib import Path


class BudgetPause(RuntimeError):
    """The order used up its budget: it waits for the operator, it does not fail."""


class Budget:
    def __init__(self, job):
        self.path = Path(job) / "budget.json"
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
            self.used, self.spent = dict(data["used"]), data["spent"]
        except (OSError, ValueError, KeyError, TypeError):
            self.used, self.spent = {}, None

    def _save(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_name("budget.json.tmp")
        tmp.write_text(json.dumps({"used": self.used, "spent": self.spent}), encoding="utf-8")
        tmp.replace(self.path)

    def check(self):
        """BudgetPause when an earlier pass ran out: nothing more is opened or spent."""
        if self.spent:
            raise BudgetPause(self.spent)

    def spend(self, what, limit):
        """Count one call before it starts, so a worker that dies during the call still
        counts it. Over the limit: BudgetPause, on this pass and every later one."""
        if self.used.get(what, 0) >= limit:
            self.spent = f"the budget is spent: {limit} {what}"
            self._save()
            self.check()
        self.used[what] = self.used.get(what, 0) + 1
        self._save()

    def give_back(self, what):
        """The call never reached the engine or the detector."""
        self.used[what] -= 1
        self._save()
