# Muzawed (مزوّد)

A Django marketplace that connects local suppliers in Saudi Arabia with small food businesses: food trucks, cloud kitchens, small restaurants and home-based businesses.

> منصة تربط الموردين المحليين في السعودية بالمشاريع الغذائية الصغيرة. المشروع الختامي لفريق من أربع مطوّرات في معسكر تطوير الويب الشامل، أكاديمية طويق، ٢٠٢٥.

## Team

Manar Alamri, Sabreen, Wijdan Alqarni and Raghad Alqarni.

Raghad worked mainly on front-end styling and page layout across the platform, and fixed bugs on the supplier-facing pages.

## What it does

**For food businesses**
- Browse products by category and open a product's details.
- Add products to a cart and place an order.
- Pay by card (through Moyasar), cash, or deferred payment.
- Open a support report and follow the replies.

**For suppliers**
- Apply to join with commercial details, delivery cities and working days. An admin approves or rejects the request.
- Add, edit and remove products and track stock.
- See reports on revenue, customer behaviour and product performance.

**For admins**
- Review supplier requests and manage suppliers and business accounts.
- Follow orders, contact messages and support reports, and reply to reports.

Users get in-site notifications for events such as order and request updates.

## Stack

Django 5.2, SQLite, Django templates, HTML, CSS and JavaScript, Pillow for images, Moyasar for card payments.

The project is split into Django apps: `accounts`, `products`, `order`, `payment`, `supplier`, `administration`, `support`, `notification` and `main`.

## Run it locally

```bash
cd Muzawed
python -m venv venv
venv\Scripts\activate            # macOS/Linux: source venv/bin/activate
pip install -r ../requirements.txt python-dotenv
python manage.py migrate
python manage.py runserver
```

Card payments need Moyasar test keys in a `.env` file next to `manage.py`:

```
MOYASAR_PUBLIC_KEY=pk_test_...
MOYASAR_SECRET_KEY=sk_test_...
```

## Design documents

- [User stories](https://drive.google.com/file/d/1dffaQKA2JJ0vbCDkAXhL-24DlbfgaVSn/view?usp=sharing)
- [UML diagram](https://lucid.app/lucidspark/b64e4cb2-af03-44e9-86e5-5073480b9f18/edit?viewport_loc=335%2C-1469%2C5120%2C2374%2C0_0&invitationId=inv_cc43fbe7-67a0-4e2a-8d70-5831acf2ccba)
- [Wireframes in Figma](https://www.figma.com/design/Xp97Uy0bpOxUb1zp8zZ7LW/%D9%85%D8%B2%D9%88%D8%AF?node-id=0-1&t=XI1V5C915lh5eAIh-1)

## Notes

This is a bootcamp project and is set up for local development only: `DEBUG` is on and the Django secret key in `settings.py` is a development key.
