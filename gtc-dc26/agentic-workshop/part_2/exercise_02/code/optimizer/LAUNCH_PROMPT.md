# Launch prompt

Work in ../optimizer. Read
../optimizer/AGENTS.md and run 20 sequential rounds in
this main chat. Use the untouched
baseline first. For each subsequent round: state one brief hypothesis, edit the
optimizer, run `python run_round.py qaoa_depth15`, read the result, then choose
the next hypothesis. No batches or subagents. Keep progress concise. The learner
may stop and continue from the ledger. After round 20, restore the exact winning
source, write brief findings and caption, create the plots and verify completion.
