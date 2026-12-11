# data/

Everything the Archive to FAST channel pipeline and the Trends finder read is in **`data/out`**: the files that never
change in `data/out/constant/`, the files a run rewrites at the top. See `data/out/README.md` for each file.

```bash
make regional-data     # data/regional.py: invented Indian films, dramas and their rights, as CSV lists (data/out/constant/regional/)
make regional-build    # data/regional_canon.py: the lists become the archive files in data/out/constant/ (and the answer key in constant/_key/)
make trends            # scout/trends.py: the last 10 days of Tamil and Telugu trends into data/out/live/
make build-out         # scout/build_out.py: checks the trends, then writes the trend files the pipeline reads
```

- India is the only territory. A title's language and state, and a contract's languages and states, are columns in
  the extension files (`titles_regional.csv`, `contract_scope.csv`, `title_rights_scope.csv`, `rights_holders.csv`).
- `contracts_gen.py` writes the contract text and holds the rights oracle; `templates/` is the committed text pool.
- The answer key (`data/out/constant/_key/`) is read only by `research/eval.py`. The system never reads it.
- The worked sample has its own generator: `examples/sample_reviews/data/generate.py`.
