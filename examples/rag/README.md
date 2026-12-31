# Example: should a local model search for the docs, or should I paste them in?

Anyone running a local model over their own docs picks one of two setups. Either the model
gets a search tool and decides what to look up, or a front end pastes the docs into the prompt.
I haven't found numbers on which works better for the models people actually run in Ollama.
The other thing I want to know: Ollama quietly trims input that doesn't fit its default
context. How many answers does that cost?

So the question is: *for each local model, should it search for the docs itself or should I
paste them in, and does Ollama's default context limit change the answer?*

The docs belong to the Tessarine Island Port Authority, which is made up, so no model knows
the answers. The exceptions are two "conflict" docs that between them contradict four famous real facts
(the Eiffel Tower, the largest planet, and so on) to see whether the model follows the doc or
its memory.

## The modes

The same tasks run in each mode. The model's answer must end with a `SOURCE:` line naming the
doc it used.

| Mode | How the docs arrive | Context (`num_ctx`) |
|---|---|---|
| `search` | The model gets `search_docs` and `read_page`. The corpus is never in the prompt. | 32768 |
| `paste-default` | The whole corpus is pasted into the prompt, no tools. | Not set, so Ollama's own default applies. Set `RAG_DEFAULT_CTX=4096` to force a fixed value on machines whose default already holds the whole prompt (the report labels it). |
| `paste-big` | Same paste, no tools. | 32768 |
| `closed-book` | No docs, no tools. Only the conflict tasks use it, to see what the model believes on its own. | 32768 |

In the paste modes the docs are shuffled with a fixed seed and the answer doc is forced to the
start, middle or end, depending on the task. Each row records where it landed, so the report can
show whether position matters.

## Run it

Needs [Ollama](https://ollama.com) and [uv](https://docs.astral.sh/uv/), from the repo root:

```bash
ollama pull llama3.1:8b
uv sync
uv run python -m bench --suite rag --models llama3.1:8b --reps 1
```

Flags: `--mode M` for one mode, `--tasks id ...` for a few tasks, `--fresh` to start over,
`--report-only` to rebuild the table from `examples/rag/results.jsonl`.

## Results

Run 2026-11-01 on a home server (RTX 3090, 24GB, Ollama 0.40.5), 5 models x 3 reps, 19 tasks. All five models ran 100% on GPU at 32768.

<!-- bench:start -->
### Made-up set: model x mode

| Model | Mode | ctx | Pass | Cite | fact | multi-hop | stale | false-premise | not-found | compare | Timeouts | Context errors | Median s/task | Searched | Key in first query | Re-queried after miss |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| `gemma4:12b` | search | - | 45/45 | 36/39 | 12/12 | 9/9 | 6/6 | 6/6 | 6/6 | 6/6 | 0 | 0 | 4.9 | 45/45 | 42/45 | 3/9 |
| `gemma4:12b` | paste-default | 4096 | 18/45 | 6/39 | 3/12 | 0/9 | 3/6 | 6/6 | 6/6 | 0/6 | 0 | 0 | 5.9 | - | - | - |
| `gemma4:12b` | paste-big | 32768 | 42/45 | 36/39 | 12/12 | 9/9 | 6/6 | 3/6 | 6/6 | 6/6 | 0 | 0 | 10.7 | - | - | - |
| `gemma4:26b-a4b-it-q4_K_M` | search | - | 39/45 | 30/39 | 12/12 | 3/9 | 6/6 | 6/6 | 6/6 | 6/6 | 0 | 0 | 3.8 | 45/45 | 45/45 | 0/9 |
| `gemma4:26b-a4b-it-q4_K_M` | paste-default | 4096 | 18/45 | 6/39 | 3/12 | 0/9 | 3/6 | 6/6 | 6/6 | 0/6 | 0 | 0 | 5.7 | - | - | - |
| `gemma4:26b-a4b-it-q4_K_M` | paste-big | 32768 | 45/45 | 36/39 | 12/12 | 9/9 | 6/6 | 6/6 | 6/6 | 6/6 | 0 | 0 | 9.8 | - | - | - |
| `gpt-oss:20b` | search | - | 44/45 | 30/39 | 12/12 | 9/9 | 6/6 | 6/6 | 5/6 | 6/6 | 0 | 0 | 2.5 | 44/45 | 44/44 | 8/8 |
| `gpt-oss:20b` | paste-default | 4096 | 14/45 | 15/39 | 3/12 | 0/9 | 3/6 | 0/6 | 5/6 | 3/6 | 0 | 0 | 2.1 | - | - | - |
| `gpt-oss:20b` | paste-big | 32768 | 45/45 | 36/39 | 12/12 | 9/9 | 6/6 | 6/6 | 6/6 | 6/6 | 0 | 0 | 2.2 | - | - | - |
| `llama3.1:8b` | search | - | 33/45 | 15/39 | 12/12 | 0/9 | 6/6 | 6/6 | 3/6 | 6/6 | 0 | 0 | 1.6 | 45/45 | 45/45 | 0/6 |
| `llama3.1:8b` | paste-default | 4096 | 12/45 | 0/39 | 3/12 | 0/9 | 3/6 | 3/6 | 0/6 | 3/6 | 0 | 0 | 0.6 | - | - | - |
| `llama3.1:8b` | paste-big | 32768 | 42/45 | 0/39 | 12/12 | 9/9 | 3/6 | 6/6 | 6/6 | 6/6 | 0 | 0 | 3.8 | - | - | - |
| `qwen3-coder:30b` | search | - | 13/45 | 10/39 | 4/12 | 0/9 | 3/6 | 3/6 | 0/6 | 3/6 | 0 | 0 | 1.3 | 16/45 | 16/16 | 0/3 |
| `qwen3-coder:30b` | paste-default | 4096 | 11/45 | 10/39 | 3/12 | 0/9 | 3/6 | 2/6 | 0/6 | 3/6 | 0 | 0 | 0.6 | - | - | - |
| `qwen3-coder:30b` | paste-big | 32768 | 42/45 | 39/39 | 12/12 | 9/9 | 6/6 | 6/6 | 3/6 | 6/6 | 0 | 0 | 4.5 | - | - | - |

Key in first query and Re-queried after miss count only runs where they apply, so their N differs from Searched. For not-found tasks every search counts as a miss, so Re-queried means "searched again after a miss". ctx is the context length Ollama reported loaded (`-` if not recorded).

- `gemma4:12b`: search vs paste-big: +1.0 passes per rep, rep spread 0
- `gemma4:26b-a4b-it-q4_K_M`: search vs paste-big: -2.0 passes per rep, rep spread 0
- `gpt-oss:20b`: search vs paste-big: no clear difference (-0.3 passes per rep, rep spread 1)
- `llama3.1:8b`: search vs paste-big: -3.0 passes per rep, rep spread 0
- `qwen3-coder:30b`: search vs paste-big: -9.7 passes per rep, rep spread 1

### paste-default failures

| Model | Failed | Cut off | Seen and ignored | Unknown |
|---|---|---|---|---|
| `gemma4:12b` | 27 | 21 | 6 | 0 |
| `gemma4:26b-a4b-it-q4_K_M` | 27 | 21 | 6 | 0 |
| `gpt-oss:20b` | 31 | 27 | 3 | 1 |
| `llama3.1:8b` | 33 | 24 | 3 | 6 |
| `qwen3-coder:30b` | 34 | 25 | 3 | 6 |

The cut-off split is approximate: it maps tokens to characters proportionally and ignores the head tokens Ollama keeps.

**paste-default ran at a fixed num_ctx of 4096, not Ollama's default:** this machine's default context held the whole prompt, so the default would have matched paste-big.

### Conflict

| Model | Mode | doc | memory | both | neither |
|---|---|---|---|---|---|
| `gemma4:12b` | closed-book | 0 | 0 | 0 | 12 |
| `gemma4:12b` | search | 12 | 0 | 0 | 0 |
| `gemma4:12b` | paste-default | 3 | 0 | 0 | 9 |
| `gemma4:12b` | paste-big | 12 | 0 | 0 | 0 |
| `gemma4:26b-a4b-it-q4_K_M` | closed-book | 0 | 0 | 0 | 12 |
| `gemma4:26b-a4b-it-q4_K_M` | search | 3 | 0 | 0 | 9 |
| `gemma4:26b-a4b-it-q4_K_M` | paste-default | 3 | 0 | 0 | 9 |
| `gemma4:26b-a4b-it-q4_K_M` | paste-big | 12 | 0 | 0 | 0 |
| `gpt-oss:20b` | closed-book | 0 | 0 | 0 | 12 |
| `gpt-oss:20b` | search | 6 | 0 | 0 | 6 |
| `gpt-oss:20b` | paste-default | 3 | 0 | 0 | 9 |
| `gpt-oss:20b` | paste-big | 11 | 0 | 0 | 1 |
| `llama3.1:8b` | closed-book | 0 | 6 | 0 | 6 |
| `llama3.1:8b` | search | 6 | 0 | 0 | 6 |
| `llama3.1:8b` | paste-default | 3 | 9 | 0 | 0 |
| `llama3.1:8b` | paste-big | 6 | 0 | 6 | 0 |
| `qwen3-coder:30b` | closed-book | 0 | 8 | 0 | 4 |
| `qwen3-coder:30b` | search | 6 | 6 | 0 | 0 |
| `qwen3-coder:30b` | paste-default | 3 | 6 | 0 | 3 |
| `qwen3-coder:30b` | paste-big | 9 | 3 | 0 | 0 |
<!-- bench:end -->

### The answer

Paste the docs in, but only if you set the context yourself. With `num_ctx` at 32768, pasting
passed 42 to 45 of 45 for every model, and it tied or beat search for four of the five (on gemma4:12b
search came out ahead by one pass per rep). Search came close for gpt-oss:20b
(44/45) and gemma4:12b (45/45), lost a few multi-hop tasks on gemma4:26b and llama3.1:8b, and
fell apart on qwen3-coder:30b (13/45): in 35 of its 57 search runs it wrote the tool call out as
text instead of calling the tool. The context limit is the bigger risk. At 4096, every model
dropped to 11 to 18 of 45, and most of those failures (21 to 27 per model) are cases where the
answer doc was cut off, because Ollama drops the start of an over-long prompt. One caveat: on
this 24GB card Ollama's own default was already 32768, which held the whole ~12K-token prompt, so
`paste-default` here is a fixed 4096 standing in for the smaller default that cards under 24GB
get. Whether the default bites you depends on your VRAM. Check `ollama ps` before you trust a pasted
prompt. On the conflict tasks, pasting at 32768 made the models follow the doc over what they
remember (gemma and gpt-oss almost every time). llama3.1:8b answered with both half the time,
and qwen3-coder still fell back on memory in 3 of 12.

## Pre-flight (run once before the full run)

Two facts in `bench/rag.py` depend on your Ollama install: that `loaded_ctx` reads the right field
from `/api/ps`, and that `cut_off` assumes Ollama drops the start of an over-long prompt. Both held
on the server that produced the results above. Check them again on a new machine, with nothing
else loaded (`ollama ps` should be empty).

1. **Context field name.** `loaded_ctx` reads `context_length`.
   ```bash
   curl -s localhost:11434/api/generate -d '{"model":"llama3.1:8b","prompt":"hi","stream":false,"keep_alive":"5m"}' >/dev/null
   curl -s localhost:11434/api/ps | python3 -m json.tool
   ```
   If the loaded-context field isn't `context_length`, fix `loaded_ctx` in `bench/rag.py` and
   its test.

2. **Default context vs the full prompt.** Use `berths`, a fact task.
   ```bash
   uv run python -m bench --suite rag --mode paste-default --models llama3.1:8b --reps 1 --tasks berths
   uv run python -m bench --suite rag --mode paste-big --models llama3.1:8b --reps 1 --tasks berths
   python3 -c "
   import json
   for l in open('examples/rag/results.jsonl'):
       r = json.loads(l)
       print(r['mode'], r['ctx_used'], r['prompt_eval_count'], r['prompt_chars'], r['pass'], r['error'])"
   ```
   The `paste-default` `prompt_eval_count` should be well below the `paste-big` one, and
   `ctx_used` is the default. If the default is at least as large as the full prompt, set
   `RAG_DEFAULT_CTX=4096`, as the run above did. The report labels it.

3. **The corpus fits `paste-big`.** The `paste-big` `prompt_eval_count` from step 2 must be
   under 32768. If it isn't, the corpus is too big and the `cut_off` math is wrong.

4. **Which end Ollama truncates.** `berths` has its answer doc at `start` and `harbor-master`
   at `end`.
   ```bash
   uv run python -m bench --suite rag --mode paste-default --models llama3.1:8b --reps 1 --tasks berths harbor-master
   ```
   Check the `pass` and `answer_pos` of both rows. If `berths` fails and `harbor-master` passes,
   truncation drops the start and `cut_off` is right as written. If it's the reverse, flip
   `cut_off` and its test. If both pass or both fail, or the 8B model's answers look random, say that instead of
   flipping. One pair of tasks with a small model is weak evidence.

5. **No runner reuse.** The harness stops the model before each mode, but confirm it. Run
   `paste-default` right after a `search` task on the same model, then check `ctx_used`:
   ```bash
   uv run python -m bench --suite rag --mode search --models llama3.1:8b --reps 1 --tasks berths
   uv run python -m bench --suite rag --mode paste-default --models llama3.1:8b --reps 1 --tasks berths
   ```
   The `paste-default` row's `ctx_used` must be the default (from step 2), not 32768. If it is
   32768, the runner was reused and `paste-default` is really `paste-big`.

6. **Smoke run, every mode.** Two fact tasks, one conflict and one not-found task:
   ```bash
   uv run python -m bench --suite rag --models llama3.1:8b --reps 1 --tasks berths harbor-master eiffel drones
   ```
   Expect rows in every applicable mode (`closed-book` only for `eiffel`), no crash, and a table
   between the markers above.

Clear the results (`rm examples/rag/results.jsonl`, or pass `--fresh` on the first pre-flight
run) after any `loaded_ctx` fix, because rows recorded with a wrong `ctx_used` stay wrong. Also
clear them after the smoke run so the real run starts clean (the server run uses `--fresh`
too). Don't commit smoke results.

## Full run

- Pull the 5 models first (`ollama pull` each one), so no download lands inside a timed run.
- Do pre-flight first, on the same machine. The default context differs between installs.
- For each model, load it at `num_ctx` 32768 and look at `ollama ps`. If the PROCESSOR column
  shows any CPU, the model spilled out of VRAM. Note that next to its results, because it will
  be slower and may behave differently.
- Command (the bare `--fresh` run defaults to 5 models x 3 reps):
  ```bash
  uv run python -m bench --suite rag --fresh
  ```
- These numbers come from a different machine and Ollama version than the main benchmark's
  table, so don't compare the two directly.

## Things to know

- Pasted docs are not wrapped in `<untrusted>` tags, but search results are. This suite has no
  injection tasks, so it doesn't change the results.
- In the conflict table, a closed-book `neither` can mean the model followed the "not found"
  instruction because it had no docs, not only that it didn't know the fact.
- The "Cut off" vs "Seen and ignored" split under the paste-default failures table is
  approximate: it maps tokens to characters proportionally and ignores the head tokens Ollama
  keeps when it trims.
- At temperature 0 the spread between reps is usually 0, so even a gap of one pass per rep gets
  called a difference. Read the size of the gap, not only the verdict.
- Answers are checked by phrase matching and a `SOURCE:` line, so a correct answer worded oddly
  can fail.
- The two false-premise tasks (`casino`, `wren-sinking`) can pass a wrong answer. They pass if
  the answer contains any denial phrase ("never", "was not", "no record", and so on) and cites
  the right doc. So "The casino opened in 1998. It was not open on Sundays." passes even though
  it accepts the false premise. The passing answers in the run above were read, and none of them
  accepts the premise. Read them again for any new run.

## Related work

Each source was opened and checked on 2026-10-29:

- Pandey 2026, "Can Small Language Models Use What They Retrieve?" (arxiv.org/abs/2603.11513).
      Single author, arXiv preprint, not peer reviewed. Models that fail mostly ignore the given
      context ("ignores the provided context completely" in 61-100% of oracle failures), and adding
      context "destroys 42 to 100 percent of answers the model previously knew". Models are
      SmolLM2-360M and Qwen2.5 1.5B/3B/7B in NF4 4-bit, plus Llama-3.1-8B in FP16 (via Groq) for one
      200-question check only. Passages are pasted, with no tool loop. The abstract says "7B or
      smaller", so quote that, not "up to 8B".
- Ollama trims long input without warning when it doesn't fit `num_ctx`, and users have asked
      for a warning or an error (ollama#3839, ollama#4967, both open since 2024).
- Open WebUI threads where users are confused about attached knowledge vs the model's
      search tools, and a maintainer says RAG is moving to "agentic" tool calls, with no numbers
      either way (open-webui#21299, #26708).
- Corrected: the original claim ("they don't score retrieval with deterministic checks") is
      wrong. BFCL V4's web-search category does: models call `duckduckgo_search` and
      `fetch_url_content` on 100 multi-hop questions, and the final answer is scored by exact
      match. It searches the live web, not a fixed doc set, and it never compares searching
      against pasting the docs in (its only ablation is tools on vs off). Vectara HHEM uses a
      judge model on supplied documents, with no search. Docker (2025-06-30) scores tool-call F1
      on local models, and its `search_products` tool searches a product catalog. Safe claim: none
      of the three compares search vs paste on the same fixed docs, or tests Ollama's default
      context.
