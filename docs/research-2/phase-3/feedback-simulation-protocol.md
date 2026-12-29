# Feedback simulation protocol

After execution, the evaluator grades only the selected terminal output against released annotations. The simulator schedules at most one scalar receipt per arrival. A receipt for arrival i with delay d is due before decision i+d+1. Immediate feedback therefore arrives at the next decision. Fixed delay sets minimum equal to maximum. Variable delay samples the inclusive integer range using a domain-separated deterministic key. Audit and symmetric scalar noise have separate domains. Noise transforms y to 1−y and is a conventional bit flip for the default binary reward.

The queue orders by due round and origin. The update checks executed action, original round, delivery time and consumption. Duplicate, forged-action and future labels cannot update the policy. The policy stores its own scaled decision-time feature vector. The simulator handles missing labels and intentionally unaudited events separately, and counts receipts due beyond the horizon without applying them after the run. Role separation is enforced by data passed to the policy and by the runtime interfaces, not by a process sandbox.

The public trace contains receipt status, maturity and whether an update was applied. The SQLite journal also retains pending receipts, so its state must remain simulator-side during any future confirmatory evaluation. Full training initialization target collection is separate from the deployed learning loop. No full-action outcome vector is available to policy selection or attached to an online receipt.

The resulting signal is simulated supervision derived from benchmark evidence. It represents neither genuine production feedback nor human judgments about a generated answer.
