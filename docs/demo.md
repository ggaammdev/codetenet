# The five-minute demo

This demo checks a feature change in a small sample project against 12 coding rules: first the regex rules with the `codetenet` command alone, then all rules with `/codetenet:check` in Claude Code, or `$codetenet:check` in OpenAI's Codex CLI. The change breaks the rules on purpose, 42 times, and also contains correct code that only looks wrong, to show what CodeTenet leaves alone.

## What you need

- Python 3.12 or later, git, and [uv](https://docs.astral.sh/uv/) (or pipx).
- [Claude Code](https://code.claude.com/docs/en/setup) 2.1.346 or later, or OpenAI's [Codex CLI](https://developers.openai.com/codex), signed in, for step 5.

## 1. Install CodeTenet

```sh
uv tool install codetenet        # or: pipx install codetenet
codetenet --version
```

```text
0.4.0
```

Install the Claude Code plugin:

```sh
claude plugin marketplace add ggaammdev/codetenet
claude plugin install codetenet@codetenet
```

Or install the plugin in Codex:

```sh
codex plugin marketplace add ggaammdev/codetenet
codex plugin add codetenet@codetenet
```

To try the plugin from the clone of step 2 instead, skip these two commands; step 5 shows how.

## 2. Get the demo

The demo is part of the CodeTenet sources:

```sh
git clone https://github.com/ggaammdev/codetenet.git
cd codetenet
```

It lives in `demo/`:

- `demo/base/`: a small shop back end in three services, `services/orders-py/` (Python), `services/web-ts/` (TypeScript) and `services/billing-java/` (Java), with its 12 rules in `demo/base/.codetenet/rules/`. The code is never compiled or run; CodeTenet reads it as text.
- `demo/change/`: one feature change laid over the base (discount codes, checkout and refunds) in 42 files. It contains 42 planted violations, 14 per language and at least two per rule, plus traps: correct code that looks like a violation.
- `demo/expected.json`: the answer key, with every planted violation, trap, allowed line and old violation.

## 3. Build the demo repository

```sh
uv run python scripts/make_demo_repo.py
```

The first time, uv sets up the project's environment before running the script. Without uv, run `python3 scripts/make_demo_repo.py` with Python 3.12 or later. The script prints the files it committed and the files it left uncommitted:

```text
Built <your clone>/build/demo-repo on branch feature/checkout.
Committed on the branch (22):
  services/billing-java/src/main/java/com/shop/billing/api/ApiExceptionHandler.java
  ...
Left uncommitted (20):
  services/billing-java/src/main/java/com/shop/billing/api/dto/RefundRequest.java
  ...
```

`build/demo-repo/` is a new git repository: the base project is committed on `main`, and the branch `feature/checkout` holds the change, 22 files committed and 20 left uncommitted (edited files and new files), the way a change looks while you work on it. CodeTenet checks all of it. Running the script again builds the repository from scratch.

## 4. Check the regex rules

Go into the demo repository and look at its rules:

```sh
cd build/demo-repo
codetenet rules list
```

```text
ID                                     TITLE                                                        SEVERITY  KIND   SCOPE
api/validate-input-at-boundary         Validate request input with a schema at the API boundary     must      ai     languages: python, typescript, java; paths: **/api/**, **/routes/**
arch/db-via-repository                 Only repositories talk to the database                       must      ai     languages: python, typescript, java; paths: services/**; exclude: **/tests/**, **/src/test/**
arch/no-business-logic-in-controllers  Keep business rules out of HTTP handlers                     should    ai     languages: python, typescript, java; paths: **/api/**, **/routes/**
config/no-hardcoded-urls               Service and API addresses come from configuration            should    ai     languages: python, typescript, javascript, java; exclude: **/tests/**, **/src/test/**, **/*.test.ts
errors/no-swallowed-errors             Never swallow a caught error                                 must      ai     languages: python, typescript, javascript, java
general/no-todo-without-ticket         Every TODO names a ticket                                    should    regex  languages: python, typescript, javascript, java
java/no-system-out                     Log through SLF4J, not System.out or System.err              must      regex  languages: java; exclude: **/src/test/**
logging/no-personal-data               No personal data in logs                                     must      ai     languages: python, typescript, javascript, java
money/integer-cents                    Money is an integer number of cents                          must      ai     languages: python, typescript, javascript, java; exclude: **/tests/**, **/src/test/**
naming/boolean-prefix                  Boolean names start with is, has, can, should, was or needs  should    ai     languages: python, typescript, javascript, java
python/no-print                        Use the logger, never print                                  must      regex  languages: python; exclude: **/tests/**
typescript/no-explicit-any             No explicit any type                                         must      regex  languages: typescript
```

Four rules have a regex pattern; the other eight are judged by AI. Open any file in `.codetenet/rules/` to see a rule's statement, reason and Do / Don't examples.

Now check the change with the regex rules. This needs no Claude:

```sh
codetenet check
```

```text
services/billing-java/src/main/java/com/shop/billing/service/InvoiceService.java
     87  must    java/no-system-out  Log through SLF4J, not System.out or System.err
         System.out.println("Invoice " + invoiceId + " refunded so far: " + refundedCents + " cents");
         Suggested fix:
           log.info("Invoice {} paid", invoice.id());
           log.error("Ledger call failed for invoice {}", invoice.id(), e);

services/billing-java/src/main/java/com/shop/billing/service/RefundService.java
     45  should  general/no-todo-without-ticket  Every TODO names a ticket
         // TODO allow refunds in another currency than the invoice's
         Suggested fix:
           # TODO(SHOP-123): support partial refunds
     92  must    java/no-system-out  Log through SLF4J, not System.out or System.err
         System.out.println("Refund " + refund.id() + " paid out for invoice " + invoice.id());
         Suggested fix:
           log.info("Invoice {} paid", invoice.id());
           log.error("Ledger call failed for invoice {}", invoice.id(), e);

services/orders-py/app/services/discounts.py
     42  must    python/no-print  Use the logger, never print
         print("coupon", coupon.code, "applied to order", order.id, "discount", discount_cents)
         Suggested fix:
           logger.info("order cancelled", extra={"order_id": order.id})

services/orders-py/app/services/refunds.py
     71  should  general/no-todo-without-ticket  Every TODO names a ticket
         # TODO: refund the shipping fee too when the whole order is returned
         Suggested fix:
           # TODO(SHOP-123): support partial refunds
     76  must    python/no-print  Use the logger, never print
         print(f"refund {refund.id} paid out for order {order.id}")
         Suggested fix:
           logger.info("order cancelled", extra={"order_id": order.id})

services/web-ts/src/clients/paymentsClient.ts
     48  must    typescript/no-explicit-any  No explicit any type
         const body = (await response.json()) as any;
         Suggested fix:
           async function readPayment(response: Response): Promise<PaymentResult> {
             const body: unknown = await response.json();
             return paymentResultSchema.parse(body);
           }

services/web-ts/src/routes/checkout.ts
     10  must    typescript/no-explicit-any  No explicit any type
         function toCheckoutResponse(result: any) {
         Suggested fix:
           async function readPayment(response: Response): Promise<PaymentResult> {
             const body: unknown = await response.json();
             return paymentResultSchema.parse(body);
           }

services/web-ts/src/services/checkoutService.ts
     87  should  general/no-todo-without-ticket  Every TODO names a ticket
         // TODO: reserve the stock first so two customers can't buy the last item at the same time
         Suggested fix:
           // FIXME(SHOP-311): remove once the old checkout is gone

Allowed exceptions:
  services/orders-py/app/cli/reconcile_refunds.py:42  python/no-print  operators read this table in the terminal
  services/web-ts/src/clients/paymentsClient.ts:53  typescript/no-explicit-any  payprovider-webhooks ships without type definitions

9 finding(s) in 7 file(s): 6 must, 3 should. 42 of 42 changed file(s) checked against 4 rule(s). 2 allowed exception(s).
8 AI rule(s) also apply to this change; run codetenet:check in Claude Code or Codex to check them too.
```

The exit code is 1, because there are `must` findings. What to notice:

- **Every finding quotes the code and shows a suggested fix,** the Do example of its rule. The `general/no-todo-without-ticket` rule of the demo has Do examples only in Python and TypeScript, so its Java finding shows the Python one; give your own rules a Do example in every language they cover.
- **Two lines are allowed exceptions.** They carry a `codetenet: allow <rule-id> <reason>` comment, so they are listed with their reason instead of reported.
- **Old violations are left alone.** The base project already has a `print` in `services/orders-py/app/services/orders_service.py`, on a line the change doesn't touch, so it is not reported.
- **Look-alikes are left alone.** `refunds.py` calls a method of its own named `print_...`, which the pattern of `python/no-print` skips.

## 5. Run the full check in Claude Code or Codex

Still in `build/demo-repo/`, start Claude Code:

```sh
claude
```

If you skipped the plugin install in step 1, load the plugin from the clone for this session instead:

```sh
claude --plugin-dir ../../plugin
```

Then type:

```text
/codetenet:check
```

**In Codex,** if you skipped the plugin install in step 1, install it from the clone first:

```sh
codex plugin marketplace add ../..
codex plugin add codetenet@codetenet
```

Then start Codex in the same folder, with its default permissions and the reasoning effort that the numbers for Codex were measured at:

```sh
codex -c model_reasoning_effort="high"
```

And type:

```text
$codetenet:check
```

In either tool, the skill runs `codetenet prepare`, which runs the regex rules again and writes the AI batches:

```text
Run folder: <your clone>/build/demo-repo/.codetenet/.runs/<run-id>
42 changed file(s). Regex: 9 finding(s) from 4 rule(s), 2 silenced by allow comments.
AI: 4 batch(es) with 8 rule(s) on 42 file(s). Answer each batch-NNN.md in the findings-NNN.json it names, then run codetenet verify --run-dir with the run folder.
  batch-001.md: 13 file part(s), 8 rule(s), 655 code line(s)
  batch-002.md: 12 file part(s), 8 rule(s), 777 code line(s)
  batch-003.md: 5 file part(s), 6 rule(s), 315 code line(s)
  batch-004.md: 12 file part(s), 8 rule(s), 780 code line(s)
```

Four sub-agents judge the four batches in parallel and write their findings files into the run folder. Then the skill runs `codetenet verify --run-dir <run folder>`, which checks every AI finding against the code and prints the final report. The whole check takes about a minute. In Codex, three sub-agents start first and the fourth when they are done, and the check takes about three and a half minutes.

Claude, or Codex, shows the report grouped by file, `must` findings first, with every finding numbered and its suggested fix as a code block. The report holds the 9 regex findings of step 4 and the AI findings for the 8 AI rules. In our measured runs in Claude Code it held these findings every time:

| Rule | Kind | Findings |
|---|---|---|
| `api/validate-input-at-boundary` | AI | 4 |
| `arch/db-via-repository` | AI | 4 |
| `arch/no-business-logic-in-controllers` | AI | 3 |
| `config/no-hardcoded-urls` | AI | 3 |
| `errors/no-swallowed-errors` | AI | 5 |
| `logging/no-personal-data` | AI | 4 |
| `money/integer-cents` | AI | 5 |
| `naming/boolean-prefix` | AI | 5 |
| `general/no-todo-without-ticket` | regex | 3 |
| `java/no-system-out` | regex | 2 |
| `python/no-print` | regex | 2 |
| `typescript/no-explicit-any` | regex | 2 |
| **Total** | | **42**: 33 AI and 9 regex |

The regex findings are the same on every run. The AI findings come from Claude's judgment, so a run can differ from this by a finding or two, and the explanations are worded differently each time. In Codex, with the model `gpt-6.2-sol` at reasoning effort `high`, our measured runs held these 42 findings and one more every time: a second `arch/no-business-logic-in-controllers` finding in `services/web-ts/src/routes/checkout.ts`, on the line after the planted one.

Here is the engine's report for one file, as `codetenet verify` prints it (Claude or Codex shows the same findings in its own layout):

```text
services/orders-py/app/services/refunds.py
     54  must    logging/no-personal-data  No personal data in logs
         logger.info("refund requested by %s for order %s", customer.email, order.id)
         The log message contains the customer's email address instead of an internal ID.
         Suggested fix:
           logger.info("refund requested", extra={"customer_id": customer.id})
     60  must    money/integer-cents  Money is an integer number of cents
         payout_id = self._payments.refund(order.payment_id, refund.amount_cents / 100)
         The refund amount in cents is converted to a fractional value and sent to the payments service.
         Suggested fix:
           price_cents: int = 1999
           discount_cents = round(order.subtotal_cents * coupon.percent_off / 100)
     71  should  general/no-todo-without-ticket  Every TODO names a ticket
         # TODO: refund the shipping fee too when the whole order is returned
         Suggested fix:
           # TODO(SHOP-123): support partial refunds
     72  must    arch/db-via-repository  Only repositories talk to the database
         self._session.execute(
         The service runs an UPDATE on the session directly instead of calling an orders repository method such as set_status.
         Suggested fix:
           class RefundService:
               def complete(self, order_id: int) -> None:
                   self._orders.set_status(order_id, OrderStatus.REFUNDED)
     76  must    python/no-print  Use the logger, never print
         print(f"refund {refund.id} paid out for order {order.id}")
         Suggested fix:
           logger.info("order cancelled", extra={"order_id": order.id})
     79  should  naming/boolean-prefix  Boolean names start with is, has, can, should, was or needs
         def refundable(self, order: Order, now: datetime) -> bool:
         The method returns a boolean but its name `refundable` lacks an is/has/can/should/was/needs prefix (should be `is_refundable`).
         Suggested fix:
           def is_refundable(order: Order) -> bool:
               is_expired = order.paid_at < cutoff
```

The report ends with the three allowed exceptions and the summary line:

```text
Allowed exceptions:
  services/billing-java/src/main/java/com/shop/billing/client/PaymentGatewayClient.java:17  config/no-hardcoded-urls  the gateway's public status page has one address for every environment
  services/orders-py/app/cli/reconcile_refunds.py:42  python/no-print  operators read this table in the terminal
  services/web-ts/src/clients/paymentsClient.ts:53  typescript/no-explicit-any  payprovider-webhooks ships without type definitions

42 finding(s) in 14 file(s): 28 must, 14 should. 42 of 42 changed file(s) checked against 12 rule(s). 3 allowed exception(s).
```

If the AI part of your run differs slightly, so do the counts in the summary line; the allowed exceptions and "42 of 42 changed file(s) checked against 12 rule(s)" don't change.

Just as important is what the report leaves out. The change contains correct code that looks like a violation, and none of it should be reported, for example:

- `services/orders-py/app/services/receipts.py` divides cents by 100, but only to format a receipt line for display, which `money/integer-cents` allows;
- `services/web-ts/src/routes/miniCart.ts` ends a promise with `.catch(next)`, which passes the error on to Express instead of swallowing it;
- `services/web-ts/src/events/checkoutCompleted.ts` contains a JSON Schema `$schema` URL, which identifies a format and is not the address of a service;
- `services/orders-py/app/log_filters.py` has a `filter` method that returns a boolean without an `is` prefix, because `logging.Filter` fixes that name.

`demo/expected.json` lists every trap. The skill ends with one line saying you can ask Claude or Codex to fix findings by number, for example "fix 1 and 3". CodeTenet itself changes no code: `git status` in `build/demo-repo/` shows the same files as before the check.

## 6. Score the report (optional)

The run folder holds the report as `report.json`. From the root of your clone, compare it with the answer key:

```sh
cd ../..
uv run python scripts/score.py build/demo-repo/.codetenet/.runs/<run-id>/report.json
```

`found %` is the share of the 42 planted violations the report found, and `correct %` the share of its findings that match one. The other columns count findings on traps, old violations, allowed lines and harder traps, which should all be 0. [How it works](how-it-works.md#measured-accuracy) has the numbers we measured and what they mean.

## Next

- Ask Claude or Codex to fix a finding, then run the check again.
- Add a `codetenet: allow <rule-id> <reason>` comment above one of the regex findings of step 4 and run `codetenet check` again; the finding moves to the allowed exceptions. For an AI finding, run the check skill again instead.
- Edit a rule in `.codetenet/rules/`, or write a new one: see [writing rules](writing-rules.md).
- In your own repository, run `/codetenet:propose-rules` to have rules drafted from your code, or describe one rule to `/codetenet:add-rule`. [Skills](skills.md) has a walkthrough with this demo and a team of three repositories.
- To see the same rules shared by many repositories, with versions, locked rules and recorded exceptions, follow the [walkthrough of shared rule sets](shared-rules.md#walkthrough-with-the-demo).
- To start over, run `make_demo_repo.py` again.
