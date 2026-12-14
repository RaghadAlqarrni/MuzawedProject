# Muzawed (مزوّد)

A Django marketplace that connects local suppliers in Saudi Arabia with small food businesses: food trucks, cloud kitchens, small restaurants and home-based businesses.

> منصة تربط الموردين المحليين في السعودية بالمشاريع الغذائية الصغيرة. المشروع الختامي لفريق من أربع مطوّرات في معسكر تطوير الويب الشامل، أكاديمية طويق، ٢٠٢٥.

## Team

Manar Alamri, Sabreen, Wijdan Alqarni and Raghad Alqarni built the original version in 2025. Raghad worked mainly on front-end styling and page layout across the platform, and fixed bugs on the supplier-facing pages.

The December 2026 work described below (security review, server-side payment verification, AI support triage and tests) was done by Raghad on her fork, with Claude Code. So were the later redesign (one design system, a live price board on the home page, real product photos), the phone layout fixes across every page, and the supplier revenue report.

**Live demo:** https://muzawed.158-101-253-235.sslip.io (suppliers and prices are fictional; card payments run in Moyasar test mode). Product photos are real, from Wikimedia Commons, credited on the site's photo credits page.

## What it does

**For food businesses**
- Browse products by category and open a product's details.
- Add products to a cart and place an order.
- Pay by card (through Moyasar), cash, or deferred payment when the supplier allows it.
- Open a support report and follow the replies.

**For suppliers**
- Apply to join with commercial details, delivery cities and working days. An admin approves or rejects the request.
- Add, edit and remove products and track stock.
- See revenue per product from delivered orders, with orders still being prepared shown separately.

**For admins**
- Review supplier requests and manage suppliers and business accounts.
- Follow orders, contact messages and support reports, and reply to reports.
- See support reports sorted by an AI-suggested priority, with a one-line summary and a reply draft to review.

Users get in-site notifications for events such as order and request updates.

## The December 2026 review

I went through the views with Claude Code looking for the problems a payments company would care about first: who can change what, and whether money is verified. The access and payment issues were reproduced first, then fixed and covered by tests.

| Problem in the 2025 version | Impact | Fix |
| --- | --- | --- |
| Card payments were never charged. Choosing "card" at checkout placed the order directly, and the Moyasar page was unreachable (its URL had no order id and the amount was hard-coded) | Orders marked as card-paid with no payment | Checkout now creates a pending payment and sends the customer to Moyasar with the real amount and the order id in the payment metadata |
| The payment endpoint was CSRF-exempt and trusted whatever the browser sent, including `"status": "paid"` | Anyone could mark any order as paid | Removed. The callback reads the payment back from Moyasar's API with the secret key and checks status, amount in halalas, currency, order id and that the payment id was not used before |
| Product delete and edit had no login or ownership check, and delete worked through a plain link | Anyone, even signed out, could delete or change any supplier's products | Only the supplier who owns the product can edit it. Delete requires a POST with a CSRF token |
| "My orders" listed every customer's orders | Data leak between businesses | Each user sees only their own orders |
| Any signed-in user could open another user's cart, remove its items, delete it or check it out | Tampering with other customers' carts and stock | Every cart action checks that the cart belongs to the user |
| Deferred payment could be chosen by editing the form, even when the supplier did not offer it | Unapproved credit | The server checks which payment methods the supplier allows |
| `CartItem.save()` wrote to the database twice | `CartItem.objects.create()` crashed, and the extra queries ran on every cart change | The subtotal is computed before one save |
| Stock was reduced item by item without a transaction | Two orders at once could oversell | Checkout runs in one transaction with row locks and a stock check |
| Secret key in the code, `DEBUG = True` | Unsafe to deploy | Settings come from environment variables and the app refuses to start in production without a secret key |
| A 1 MB logo on every page, and uploaded files (including a user's attachment) committed to git | Slow pages, repo noise | Logo images resized (1,066 KB to 273 KB, same look), uploads ignored by git |

### Second pass: treating it as a live product

A second review looked at every view from an attacker's side and walked through the site as a customer, a supplier and an admin on desktop and phone.

| Problem | Impact | Fix |
| --- | --- | --- |
| Any supplier could open, accept, reject or delete another supplier's orders | Sabotage between competitors, data leak | Orders are looked up only within the signed-in supplier's own orders |
| Supplier account deletion ran on a GET request | A link on any website could delete a signed-in supplier's account | POST only, with the password re-entered |
| Visiting the supplier profile pages created a supplier profile for any customer | Customers could unlock supplier features | Profiles are never created implicitly |
| Unapproved and rejected suppliers were listed and could sell | Unvetted sellers on the marketplace | Only accepted suppliers appear; their stores and products are hidden otherwise |
| Add-to-cart accepted a product from another supplier, ignored stock and created empty orders | Wrong orders sent to suppliers | Product, supplier, stock and account type are checked |
| Commercial documents and complaint attachments were public URLs, and any file type was accepted | Leaked registration documents; stored XSS through an uploaded HTML file | Private storage behind permission checks; PDF, JPG and PNG only, checked by content |
| The suppliers page crashed for signed-in customers once two suppliers covered the same city | Main browsing page down | Cities matched by name; bad filter values ignored |
| Unpaid card orders looked like normal orders to suppliers | Goods delivered without payment | Shown as awaiting payment and cannot be accepted until Moyasar confirms; rejected or deleted orders return their stock |
| No password rules, no lockout, open redirects, GET logout | Account takeover risk | Password validation, lockout after 5 failures, safe redirects, POST logout, password reset |
| Known vulnerabilities in Pillow and python-dotenv | 79 advisories | Upgraded; `pip-audit` is clean |

UX fixes from the walkthrough: customers were sent to `/supplier/` after signing in, the complaint form silently refused short descriptions, the cart total was cut off on phones, Bootstrap's script loaded twice (breaking dropdowns), a script error on the contact page, a sideways scroll on the home page, wrong units on the product page, and blocking browser alerts.

## AI support triage

When a food business or supplier opens a support report, a language model (Google Gemini by default, Claude as a fallback) reads it and returns:

- a **priority** (urgent, high, normal, low) using written rules: spoiled cold-chain goods and money taken wrongly are urgent, questions are low;
- a **one-line Arabic summary** and the reason for the priority;
- the **category** it thinks fits, shown to the admin when it differs from what the user chose;
- **flags** such as `double_charge`, `food_safety` or `refund_request`;
- an **Arabic reply draft**.

To judge the case, the model also gets a short view of the reporter's last three orders: status, total, payment method and status, and how many payments were recorded. That is how it can tell that a "charged twice" report matches an order with two completed payments. No names, phone numbers or emails are sent.

How it is kept safe and useful:

- **A person sends every reply.** The draft is pre-filled on the admin's reply page with a label. Each reply records whether it started from the AI draft and whether the admin edited it, which shows how often the drafts are good enough.
- **Untrusted input.** The report text is wrapped in `<report>` tags and the system prompt tells the model to treat it as data. The test data includes a report that tries "ignore previous instructions", to check that it reaches the model only inside those tags.
- **Fixed output.** The model must answer in a fixed JSON schema (Gemini structured output, or forced tool use with Claude). Unknown priorities, categories and flags are dropped or set to safe defaults before saving.
- **Failures never block users.** If the API fails, the report is saved as usual, the failure and its error are stored, and the admin can re-run triage from the reply page.
- **Backlog and scheduling.** `python manage.py triage_reports` triages open reports that have no triage yet or whose triage failed, so it can run on cron.
- **Cost tracking.** Input and output tokens are stored per report and visible in the Django admin.
- **Provider.** `GEMINI_API_KEY` selects Gemini (`GEMINI_MODEL`, default `gemini-3.8-flash`); otherwise `ANTHROPIC_API_KEY` selects Claude.
- **No key, no feature.** Without either key the AI parts are hidden and the support flow works as before.

## Tests

```bash
cd Muzawed
python manage.py test
```

60 tests cover product ownership, cart and checkout access, supplier order access, marketplace visibility, stock, payment-method rules, Moyasar verification (tampered status, amount, currency, order id, reused payment id), the payment callback, sign-up validation, account safety (deletion, implicit profiles, lockout, redirects, password reset), private uploads, security headers, and the AI triage (prompt contents, no personal data, output validation, API failure, priority sorting, draft tracking, staff-only re-run, Gemini's JSON schema and a non-JSON reply), and the supplier revenue report (only this supplier's delivered orders count). One test opens every URL as a visitor, a buyer and a supplier and fails on any server error. The Moyasar API, Gemini and Claude are replaced by fakes, so the tests need no keys or network.

## Stack

Django 5.2, SQLite or PostgreSQL, Django templates, HTML, CSS and JavaScript, Pillow, Moyasar for card payments, `requests` for payment verification, the Google GenAI and Anthropic Python SDKs for triage, WhiteNoise and Gunicorn.

The project is split into Django apps: `accounts`, `products`, `order`, `payment`, `supplier`, `administration`, `support`, `notification`, `triage` and `main`.

## Run it locally

```bash
cd Muzawed
python -m venv venv
source venv/bin/activate          # Windows: venv\Scripts\activate
pip install -r ../requirements.txt
cp .env.example .env              # set DJANGO_DEBUG=true; add Moyasar test keys and GEMINI_API_KEY if you have them
python manage.py migrate
python manage.py seed_demo        # demo suppliers, products and a food business; prints the password
python manage.py runserver
```

## Deploying

Set `DJANGO_SECRET_KEY`, `DJANGO_ALLOWED_HOSTS`, `DJANGO_CSRF_TRUSTED_ORIGINS`, the `PG*` database settings, `EMAIL_HOST_USER` and `EMAIL_HOST_PASSWORD`, the Moyasar live keys, `GEMINI_API_KEY` (or `ANTHROPIC_API_KEY`), and `TRUSTED_PROXY_COUNT=1` behind one reverse proxy (see `Muzawed/.env.example`). Keep `DJANGO_DEBUG` unset. Run `migrate`, `createcachetable` and `collectstatic`, then start Gunicorn (`gunicorn Muzawed.wsgi`). `media/` and `private_media/` need persistent storage. Schedule `python manage.py triage_reports` if you want a safety net for reports that failed triage, and turn on `DJANGO_HSTS_SECONDS` once the domain is HTTPS only.

## What I would do differently

- **Background jobs.** Triage runs right after a report is saved, so the user waits a few seconds. A queue would make it instant.
- **Payment webhooks.** The callback depends on the customer's browser coming back. Moyasar webhooks would confirm payments even if the customer closes the tab.
- **One owner per product.** Products are linked to suppliers through delivery cities. A direct supplier field on each product would make ownership checks simpler and harder to get wrong.
- **Fewer views without guards.** Most of the 2025 issues were missing checks on individual views. A shared mixin or decorator for "must own this object" would have prevented the whole class of bugs.

## Design documents (2025)

- [User stories](https://drive.google.com/file/d/1dffaQKA2JJ0vbCDkAXhL-24DlbfgaVSn/view?usp=sharing)
- [UML diagram](https://lucid.app/lucidspark/b64e4cb2-af03-44e9-86e5-5073480b9f18/edit?viewport_loc=335%2C-1469%2C5120%2C2374%2C0_0&invitationId=inv_cc43fbe7-67a0-4e2a-8d70-5831acf2ccba)
- [Wireframes in Figma](https://www.figma.com/design/Xp97Uy0bpOxUb1zp8zZ7LW/%D9%85%D8%B2%D9%88%D8%AF?node-id=0-1&t=XI1V5C915lh5eAIh-1)
