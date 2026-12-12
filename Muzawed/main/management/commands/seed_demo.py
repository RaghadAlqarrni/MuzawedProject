"""Create demo data so the marketplace can be tried end to end.

    python manage.py seed_demo

The password is printed at the end (set DEMO_PASSWORD to choose it). With
DEBUG off the command refuses to run unless --public-demo is passed, and it
creates an admin account only when DEBUG is on.
"""

import os
import secrets
from decimal import Decimal
from io import BytesIO

from django.conf import settings
from django.contrib.auth.models import User
from django.core.files.base import ContentFile
from django.core.management.base import BaseCommand, CommandError
from PIL import Image, ImageDraw

from accounts.models import ProfileBeneficiary, SupplierProfile
from products.models import Product
from supplier.models import City, CommercialInfo, Day, SupplyDetails
from support.models import Report

PRODUCTS = [
    ("طماطم بلدي", "agricultural", "vegetables", "kg", "6.50", (200, 40, 40)),
    ("خس روماني", "agricultural", "vegetables", "kg", "9.00", (60, 150, 60)),
    ("لبن طازج", "processed", "dairy_products", "liter", "5.75", (230, 230, 220)),
    ("دجاج مبرد", "processed", "meat_products", "kg", "19.90", (240, 200, 160)),
]


class Command(BaseCommand):
    help = "Create demo suppliers, products, a food business and support reports."

    def add_arguments(self, parser):
        parser.add_argument("--public-demo", action="store_true", help="Allow running with DEBUG off.")

    def handle(self, *args, public_demo=False, **options):
        if not settings.DEBUG and not public_demo:
            raise CommandError("DEBUG is off. Pass --public-demo if this really is a demo site.")
        self.password = os.environ.get("DEMO_PASSWORD") or secrets.token_urlsafe(9)
        for number, label in Day.DaysChoices.choices:
            Day.objects.get_or_create(name=number)

        farm = self._supplier("farm_fresh", "مزارع الخير", "مورد خضار ومنتجات ألبان طازجة يوميًا في الرياض.", accepted=True)
        if not farm.cities_covered.exists():
            city = City.objects.create(city="riyadh")
            city.suppliers.add(farm)
            for name, category, sub, unit, price, color in PRODUCTS:
                product = Product(name=name, description=f"{name} بجودة عالية للمطاعم والمطابخ.", price=Decimal(price),
                                  stock=200, unit=unit, category=category, subcategory=sub, City=city, min_order_quantity=1)
                product.image.save("p.png", ContentFile(_image(color)), save=False)
                product.save()
        self._supplier("new_supplier", "مورد جديد", "طلب توثيق قيد المراجعة.", accepted=False)

        user, created = User.objects.get_or_create(username="burger_truck", defaults={"email": "truck@muzawed.local", "first_name": "عبدالله", "last_name": "التميمي"})
        if created:
            user.set_password(self.password)
            user.save()
            ProfileBeneficiary.objects.create(user=user, name=user.get_full_name(), contact_info="0501234567", city="riyadh")
            Report.objects.create(user=user, category="product", subject="الدجاج وصل غير مبرد",
                                  description="طلبية الدجاج اليوم وصلت حرارتها عالية وما قدرت أستخدمها، المطعم يفتح الساعة ٤.")
            Report.objects.create(user=user, category="other", subject="استفسار عن الدفع الآجل",
                                  description="هل يمكن تفعيل الدفع الآجل لمدة ٣٠ يوم لمشروعي؟")

        users = "farm_fresh, new_supplier, burger_truck"
        if settings.DEBUG and not User.objects.filter(username="admin").exists():
            User.objects.create_superuser("admin", "admin@muzawed.local", self.password)
            users += ", admin"
        self.stdout.write(self.style.SUCCESS(f"Demo data ready. Users: {users}. Password for new users: {self.password}"))

    def _supplier(self, username, store_name, description, accepted):
        user, created = User.objects.get_or_create(username=username, defaults={"email": f"{username}@muzawed.local", "first_name": store_name})
        if created:
            user.set_password(self.password)
            user.save()
        status = SupplierProfile.RequestStatusChoises.ACCEPTED if accepted else SupplierProfile.RequestStatusChoises.PENDING
        supplier, _ = SupplierProfile.objects.get_or_create(user=user, defaults={"name": store_name, "contact_info": "0550000000", "status": status, "is_active": accepted})
        CommercialInfo.objects.get_or_create(supplier=supplier, defaults={
            "store_name": store_name, "store_description": description,
            "bank_account_name": store_name, "bank_account_number": "000000000", "bank_name": "Demo Bank",
        })
        details, made = SupplyDetails.objects.get_or_create(supplier=supplier, defaults={
            "supply_sector": "both", "delivery_service": "both", "fast_service_details": 3,
            "order_lead_time_days": 2, "is_available": True, "late_payment_options": accepted,
        })
        if made:
            details.supply_days.set(Day.objects.all())
            details.logo.save("logo.png", ContentFile(_image((38, 79, 63))), save=True)
        return supplier


def _image(color) -> bytes:
    image = Image.new("RGB", (600, 400), color)
    draw = ImageDraw.Draw(image)
    for x in range(0, 600, 40):
        draw.line([(x, 400), (x + 200, 0)], fill=tuple(min(c + 25, 255) for c in color), width=3)
    buffer = BytesIO()
    image.save(buffer, "PNG")
    return buffer.getvalue()
