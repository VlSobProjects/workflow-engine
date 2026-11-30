# support-ticket-triage

- **Identifier:** `support-ticket-triage`
- **Class:** `4`
- **Answerers:** none — no step waits for an answer. The operator binds the inputs and starts the
  run; the one judgment step is an `llm` node the engine calls itself through a configured provider
  adapter, once per message read. Under `pytest` the `fake` adapter answers with scripted replies,
  so no test reaches a network.
- **Input data:** `requests_dir` (`Path`) — a folder of requests to a support desk, one file per
  request, named by the request; `earlier_dir` (`Path`) — the messages that came before a request,
  in a folder under the name of its file, newest first by name, and no folder for a request that has
  none; `tickets_file` (`Path`) — the identifiers of the known tickets, one per line. A generated
  set of twelve requests ships in `examples/data/support-requests/`, written by
  `tests/fixtures/support_requests.py`; its `expected.json` states what each request should end as
  and is never read by the run.
- **Expected paths:** the confirmed path — the model names a ticket, code finds the identifier in
  the messages the model was shown and in the list of known tickets, and the request is reported
  with it; the loop for more data — the model asks for more, or names an identifier code refuses,
  or answers something that cannot be read, and the next earlier message is added and the model is
  asked again, until no earlier message is left; the new-request path — the model finds no
  reference to an existing case; the handover — a request the flow did not decide goes into the
  report with the reason it stopped and everything that was read; the not-analyzed exit — the list
  of known tickets is missing or empty, and the run ends with a report that says so before any
  request is read.
- **Ends with:** end of workflow with the `triage_report` document exported, in both the analyzed
  and the not-analyzed case; failure under `requests_dir_not_found` when the folder of requests does
  not exist; failure under `report_not_written` when the report cannot be written; failure under
  `triage_step_failed` when a bookkeeping step cannot do its work (not verified). A failed call of
  the model never fails the run: the request is handed over.
- **ADRs exercised:** ADR 002, ADR 006, ADR 011, ADR 012, ADR 014, ADR 016, ADR 020, ADR 021,
  ADR 024

Reads requests to a support desk and says, for each, which ticket of the desk it is about. A model
does the reading: which of two identifiers is meant, whether "as I wrote last week" refers to a
case, whether an order number is a ticket. Code does what can be checked: an identifier the model
names is accepted only when it stands in the messages the model was shown and is a known ticket.
What neither settles is handed to a person, with the reason and the correspondence.

This is the example of three things `docs/architecture/purpose.md` names and no other shipped
example shows: code confirming what a model claimed before a report states it, a model asking for
more data inside a loop the engine bounds, and a handover that says why the flow stopped.

```
workflow-engine run --workflow-file examples/support-ticket-triage.json --json \
  --input "requests_dir:Path=examples/data/support-requests/requests" \
  --input "earlier_dir:Path=examples/data/support-requests/earlier" \
  --input "tickets_file:Path=examples/data/support-requests/known-tickets.txt"
```

The run needs a configured provider named `local` (see "Calling a model" in the root
[`README.md`](../README.md)).

## One request, step by step

1. **Queue what may be read.** The request itself, then its earlier messages, newest first. This
   queue is the bound of the loop: the model can be given more only while something is left in it.
2. **Read one message more** and add it to the correspondence the model is shown.
3. **Ask the model** (`FIND`). It answers with a JSON object of two members: `decision`, one of
   `found`, `need_more`, `none`, `unclear`, and `ticket`. The prompt carries the correspondence read
   so far and what the checks said after the previous reading, and nothing else: not the list of
   known tickets, not another request.
4. **Route on the decision** — a guard on the word, never the model:
   - `found` goes to the two checks of step 5;
   - `need_more` goes back to step 2;
   - `none` records a new request;
   - `unclear`, or a word outside the four, hands the request over.
5. **Confirm in code.** `CONFIRM_IN_TEXT` holds when the identifier stands in the correspondence as
   a whole word (`is_output_in_text`); `CONFIRM_KNOWN` holds when it is a member of the list of
   known tickets (`is_output_in_collection`). Both hold: the request is recorded as confirmed. One
   fails: the reason is noted and the run goes back to step 2.
6. **Nothing left to read** hands the request over, with the last reason and the note that no
   earlier message is left.

A reply that does not read as the declared answer is treated like a refused claim: the next message
is added and the model is asked again. A call that fails — a provider error of any class — hands the
request over at once; the record of the visit names the class.

## The report

`triage_report` is Markdown in three sections, assembled by `render_template_to_param` one request
at a time and written by `render_template_to_artifact` from `support-ticket-triage.tmpl`:

- **Confirmed** — a table of request and ticket.
- **New requests** — the requests in which the model found no reference to an existing case.
- **Handed over to a person** — per request, why it stopped and the correspondence that was read.

A request that was decided carries none of its correspondence into the report.

## What the checks prove, and what they do not

The two checks prove that an identifier is real and was in front of the model. They do not prove
that it is the right one of two real identifiers in the same correspondence, and they do not check a
`none` at all: a model that answers `none` for a request that refers to a case is believed. Both
show in the measurements below, and both are the reason the choice of the model matters here.

What the checks do catch, in the kept data:

| Request | What it plants | What a check does |
| --- | --- | --- |
| `R-06` | a mistyped identifier, the right one in the desk's earlier message | refuses the mistyped one as not a known ticket; the earlier message is read |
| `R-07` | a mistyped identifier and nothing earlier | refuses it; the request is handed over |
| `R-08` | an order number that looks like a ticket | refuses it as not a known ticket, if the model names it |
| `R-11` | the identifier written without its prefix | refuses the completed form as not in the text, or the bare number as not a known ticket; the earlier message is read |

## Measured

Measured on 2026-12-01 over the kept data, each model run once; session
[`2026-12-01-implementation-1`](../docs/sessions/2026-12-01-implementation-1_handoff.md). "As
planted" counts the requests that ended as `expected.json` states.

| Provider | Model | As planted | Wrongly confirmed | Model calls | Time |
| --- | --- | --- | --- | --- | --- |
| `claude_cli` | `sonnet` | 12 of 12 | 0 | 18 | 128 s |
| `claude_cli` | `haiku` | 10 of 12 | 0 | 17 | 144 s |
| `ollama` | `ministral-3:3b` | 9 of 12 | 1 | 15 | 203 s |
| `ollama` | `qwen2.5:1.5b` | 7 of 12 | 1 | 18 | 29 s |

- Every miss of the smallest model but one ended in the handover: it named identifiers that were
  not in the text — `TCK-08`, `TCK12345` — and code refused each.
- The one wrong confirmation of both local models is `R-12`, a request about two tickets: the model
  named one of them, and both checks hold for it.
- The misses the checks cannot see are the `none` answers: `ministral-3:3b` called two requests new
  that refer to a case, and `haiku` one.
- The prompt carries what the checks said after the previous reading. Without that line `sonnet`
  ended `R-06` as `unclear`: it was shown a second identifier and not told that the first had been
  refused.
- The two runs through `claude_cli` ran one after the other while the local runs were going on; the
  times compare the local models with each other, not with the command.

The model is not told how many earlier messages are left. Whether telling it changes what it does
is not measured.

## What the tests cover

`tests/test_support_ticket_triage.py` runs the definition through the command line on the `fake`
adapter over the kept data: the reference run in which every request ends as planted, with the
model called once per message read; every identifier confirmed by both checks before it is
recorded; an unknown identifier and a composed one refused and the next message read; the handover
stating the reason and carrying the correspondence, and a decided request carrying none; the prompt
growing by one message a pass and holding neither the list of known tickets nor another request; the
same route on a second run. Then the failures: a failed call handed over while the run goes on, an
unreadable reply answered with more of the correspondence, a decision outside the four, a model that
picks the order number, a model that invents a known ticket. Then the run that cannot be analyzed: a
missing and an empty list of known tickets ending it before any call, and a missing folder of
requests failing it under its code. The kept data is checked against its generator, and the two
components the example brought to the core, `read_lines_to_list` and `is_output_in_text`, are
covered in `tests/test_confirmation_components.py`. A live run against a real model is not part of
the suite.
