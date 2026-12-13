"""Create demo data so the marketplace can be tried end to end.

    python manage.py seed_demo

The password is printed at the end (set DEMO_PASSWORD to choose it). With
DEBUG off the command refuses to run unless --public-demo is passed, and it
creates an admin account only when DEBUG is on.

Suppliers are fictional. Product photos are real, downloaded from Wikimedia
Commons on the machine that runs the command (see main/photo_credits.py, which
also feeds the credits page). If a download fails, a plain generated image is
used and the next run tries again. Running the command again updates the demo
records in place instead of duplicating them.
"""

import os
import secrets
import urllib.request
from decimal import Decimal
from io import BytesIO
from pathlib import Path
from urllib.parse import quote

from django.conf import settings
from django.contrib.auth.models import User
from django.core.files.base import ContentFile
from django.core.management.base import BaseCommand, CommandError
from PIL import Image, ImageDraw, ImageFont, ImageOps

from accounts.models import ProfileBeneficiary, SupplierProfile
from main.photo_credits import COMMONS_FILE_URL, PHOTOS
from products.models import Product
from supplier.models import City, CommercialInfo, Day, SupplyDetails
from support.models import Report

SUPPLIERS = {
    "farm_fresh": {
        "store_name": "مزارع الخير",
        "description": "خضار وأعشاب وتمور من مزارع الخرج والقصيم، تُقطف قبل التوصيل بيوم وتصل المطابخ في الرياض كل صباح.",
        "logo_letter": "خ", "color": (47, 107, 79),
        "delivery": "both", "lead_days": 1, "late_payment": True,
    },
    "dairy_hill": {
        "store_name": "ألبان تلة الصباح",
        "description": "ألبان طازجة تُعبأ يوميًا وتُنقل مبردة. نورّد للمقاهي ومطاعم الفطور في الرياض.",
        "logo_letter": "ت", "color": (45, 86, 140),
        "delivery": "fast", "lead_days": 1, "late_payment": False,
    },
    "nakheel_poultry": {
        "store_name": "دواجن قرية النخيل",
        "description": "دجاج مبرد يُذبح يوميًا ويُنقل بسيارات مبردة. الطلب قبل الساعة ٨ مساءً يصل صباح اليوم التالي.",
        "logo_letter": "ن", "color": (160, 72, 44),
        "delivery": "both", "lead_days": 1, "late_payment": True,
    },
}

# key, supplier, name, category, subcategory, unit, price, minimum order, description
PRODUCTS = [
    ("tomato", "farm_fresh", "طماطم بلدي", "agricultural", "vegetables", "kg", "6.50", 5,
     "طماطم حمراء متوسطة الحجم من مزارع الخرج. مناسبة للصلصات والسلطات، وتُفرز قبل الشحن."),
    ("lettuce", "farm_fresh", "خس روماني", "agricultural", "vegetables", "unit", "3.50", 10,
     "رؤوس خس روماني مقرمشة، تُغسل وتُبرّد قبل التوصيل. يُباع بالحبة."),
    ("onion", "farm_fresh", "بصل أحمر", "agricultural", "vegetables", "kg", "3.25", 10,
     "بصل أحمر للطبخ اليومي، يُعبأ في أكياس شبكية من ١٠ كيلو."),
    ("cucumber", "farm_fresh", "خيار بلدي", "agricultural", "vegetables", "kg", "5.50", 5,
     "خيار صغير الحجم من البيوت المحمية، مناسب للمخللات والسلطات."),
    ("sweet_potato", "farm_fresh", "بطاطا حلوة", "agricultural", "vegetables", "kg", "8.75", 5,
     "بطاطا حلوة متوسطة الحجم، مناسبة للفرن والقلي."),
    ("lemon", "farm_fresh", "ليمون", "agricultural", "fruits", "kg", "7.00", 3,
     "ليمون كثير العصير للمشروبات والتتبيلات."),
    ("mint", "farm_fresh", "نعناع طازج", "agricultural", "herbs", "packet", "2.00", 10,
     "حزم نعناع تُقطف صباحًا، للشاي والمشروبات والسلطات."),
    ("dates", "farm_fresh", "تمر مجدول", "agricultural", "fruits", "kg", "48.00", 2,
     "تمر مجدول درجة أولى من القصيم، حبات كبيرة طرية. مناسب للضيافة والحلويات."),
    ("laban", "dairy_hill", "لبن طازج", "processed", "dairy_products", "liter", "5.75", 12,
     "لبن كامل الدسم يُعبأ يوميًا في عبوات لتر. يُحفظ مبردًا حتى ٧ أيام."),
    ("chicken", "nakheel_poultry", "دجاج مبرد", "processed", "meat_products", "kg", "19.90", 10,
     "دجاج كامل مبرد بين ١٠٠٠ و١٢٠٠ غرام، يُذبح يوميًا ويُنقل مبردًا."),
]

PHOTO_SIZE = (1000, 750)
MAX_DOWNLOAD = 15 * 1024 * 1024
FONT_DIR = Path(__file__).resolve().parent.parent / "fonts"


class Command(BaseCommand):
    help = "Create or update demo suppliers, products, a food business and support reports."

    def add_arguments(self, parser):
        parser.add_argument("--public-demo", action="store_true", help="Allow running with DEBUG off.")
        parser.add_argument("--no-download", action="store_true", help="Use generated images instead of real photos.")

    def handle(self, *args, public_demo=False, no_download=False, **options):
        if not settings.DEBUG and not public_demo:
            raise CommandError("DEBUG is off. Pass --public-demo if this really is a demo site.")
        self.password = os.environ.get("DEMO_PASSWORD") or secrets.token_urlsafe(9)
        self.download = not no_download
        self.marker_dir = Path(settings.MEDIA_ROOT) / ".demo-photos"
        self.marker_dir.mkdir(parents=True, exist_ok=True)
        for number, label in Day.DaysChoices.choices:
            Day.objects.get_or_create(name=number)

        cities = {username: self._supplier(username, data) for username, data in SUPPLIERS.items()}
        demo_city_ids = [city.id for city in cities.values()]
        photos = 0
        for key, supplier, name, category, sub, unit, price, minimum, description in PRODUCTS:
            photos += self._product(key, cities[supplier], demo_city_ids, name, category, sub, unit, price, minimum, description)

        self._pending_supplier()
        self._food_business()

        users = ", ".join(SUPPLIERS) + ", new_supplier, burger_truck"
        if settings.DEBUG and not User.objects.filter(username="admin").exists():
            User.objects.create_superuser("admin", "admin@muzawed.local", self.password)
            users += ", admin"
        self.stdout.write(f"Real product photos on disk: {photos} of {len(PRODUCTS)}.")
        self.stdout.write(self.style.SUCCESS(f"Demo data ready. Users: {users}. Password for new users: {self.password}"))

    # -- accounts -----------------------------------------------------------------------------

    def _user(self, username, first_name, email):
        user, created = User.objects.get_or_create(username=username, defaults={"email": email, "first_name": first_name})
        if created:
            user.set_password(self.password)
            user.save()
        return user

    def _supplier(self, username, data):
        user = self._user(username, data["store_name"], f"{username}@muzawed.local")
        accepted = SupplierProfile.RequestStatusChoises.ACCEPTED
        supplier, _ = SupplierProfile.objects.get_or_create(
            user=user, defaults={"name": data["store_name"], "contact_info": "0550000000", "status": accepted, "is_active": True})
        supplier.name, supplier.status, supplier.is_active = data["store_name"], accepted, True
        supplier.save()

        info, _ = CommercialInfo.objects.get_or_create(supplier=supplier, defaults={
            "store_name": data["store_name"], "store_description": data["description"],
            "bank_account_name": data["store_name"], "bank_account_number": "000000000", "bank_name": "Demo Bank",
        })
        info.store_name, info.store_description = data["store_name"], data["description"]
        info.save()

        details, made = SupplyDetails.objects.get_or_create(supplier=supplier, defaults={"supply_sector": "both"})
        details.delivery_service = data["delivery"]
        details.order_lead_time_days = data["lead_days"]
        details.fast_service_details = 3
        details.is_available = True
        details.late_payment_options = data["late_payment"]
        if made:
            details.save()
            details.supply_days.set(Day.objects.all())
        marker = self.marker_dir / f"logo-{username}-v2"
        if not marker.exists() or not details.logo:
            details.logo.save("logo.png", ContentFile(_logo(data["logo_letter"], data["color"])), save=False)
            marker.touch()
        details.save()

        city = supplier.cities_covered.filter(city="riyadh").first()
        if city is None:
            city = City.objects.create(city="riyadh")
            city.suppliers.add(supplier)
        return city

    def _pending_supplier(self):
        user = self._user("new_supplier", "مورد جديد", "new_supplier@muzawed.local")
        supplier, _ = SupplierProfile.objects.get_or_create(user=user, defaults={
            "name": "مطحنة الوادي", "contact_info": "0550000001",
            "status": SupplierProfile.RequestStatusChoises.PENDING, "is_active": False})
        CommercialInfo.objects.get_or_create(supplier=supplier, defaults={
            "store_name": "مطحنة الوادي", "store_description": "طلب توثيق قيد المراجعة: بهارات وحبوب مطحونة للمطاعم.",
            "bank_account_name": "مطحنة الوادي", "bank_account_number": "000000000", "bank_name": "Demo Bank"})
        SupplyDetails.objects.get_or_create(supplier=supplier, defaults={"supply_sector": "both", "delivery_service": "shipping"})

    def _food_business(self):
        user, created = User.objects.get_or_create(username="burger_truck", defaults={
            "email": "truck@muzawed.local", "first_name": "عبدالله", "last_name": "التميمي"})
        if not created:
            return
        user.set_password(self.password)
        user.save()
        ProfileBeneficiary.objects.create(user=user, name="عربة برجر الحي", contact_info="0501234567", city="riyadh")
        Report.objects.create(user=user, category="product", subject="الدجاج وصل غير مبرد",
                              description="طلبية الدجاج اليوم وصلت حرارتها عالية وما قدرت أستخدمها، المطعم يفتح الساعة ٤.")
        Report.objects.create(user=user, category="other", subject="استفسار عن الدفع الآجل",
                              description="هل يمكن تفعيل الدفع الآجل لمدة ٣٠ يوم لمشروعي؟")

    # -- products -----------------------------------------------------------------------------

    def _product(self, key, city, demo_city_ids, name, category, sub, unit, price, minimum, description) -> int:
        product = Product.objects.filter(name=name, City_id__in=demo_city_ids).first() or Product(name=name, stock=300)
        product.City = city
        product.description = description
        product.price = Decimal(price)
        product.unit = unit
        product.category = category
        product.subcategory = sub
        product.min_order_quantity = minimum
        product.min_stock_alert = 20
        if product.stock < minimum * 5:
            product.stock = 300

        marker = self.marker_dir / f"{key}.jpg.done"
        has_photo = marker.exists() and bool(product.image)
        if not has_photo:
            photo = self._fetch_photo(key) if self.download else None
            old = product.image.name if product.image else ""
            if photo:
                product.image.save(f"photo-{key}.jpg", ContentFile(photo), save=False)
                marker.touch()
                has_photo = True
            elif not product.image:
                product.image.save(f"{key}.png", ContentFile(_placeholder(name)), save=False)
            if old and old != product.image.name:
                product.image.storage.delete(old)
        product.save()
        return int(has_photo)

    def _fetch_photo(self, key):
        url = COMMONS_FILE_URL.format(name=quote(PHOTOS[key]["file"]))
        request = urllib.request.Request(url, headers={
            "User-Agent": "MuzawedDemoSeed/1.0 (portfolio demo; https://github.com/RaghadAlqarrni)"})
        try:
            with urllib.request.urlopen(request, timeout=25) as response:
                data = response.read(MAX_DOWNLOAD + 1)
            if len(data) > MAX_DOWNLOAD:
                raise ValueError("file too large")
            Image.open(BytesIO(data)).verify()
            image = ImageOps.exif_transpose(Image.open(BytesIO(data))).convert("RGB")
        except Exception as error:  # network, HTTP or image errors all fall back the same way
            self.stderr.write(f"Could not download the {key} photo ({error}); using a generated image.")
            return None
        image = ImageOps.fit(image, PHOTO_SIZE, Image.LANCZOS)
        buffer = BytesIO()
        image.save(buffer, "JPEG", quality=82, optimize=True, progressive=True)
        return buffer.getvalue()


def _font(size):
    try:
        return ImageFont.truetype(str(FONT_DIR / "Tajawal-ExtraBold-arabic.ttf"), size)
    except OSError:
        return ImageFont.load_default(size)


def _logo(letter: str, color) -> bytes:
    """A fictional supplier mark: one Arabic letter on the supplier's colour."""
    size, scale = 400, 2
    image = Image.new("RGB", (size * scale, size * scale), color)
    draw = ImageDraw.Draw(image)
    ring = tuple(round(c + (255 - c) * 0.25) for c in color)
    draw.ellipse([40 * scale, 40 * scale, (size - 40) * scale, (size - 40) * scale], outline=ring, width=6 * scale)
    font = _font(190 * scale)
    box = draw.textbbox((0, 0), letter, font=font)
    draw.text(((size * scale - (box[0] + box[2])) / 2, (size * scale - (box[1] + box[3])) / 2), letter, fill="white", font=font)
    image = image.resize((size, size), Image.LANCZOS)
    buffer = BytesIO()
    image.save(buffer, "PNG")
    return buffer.getvalue()


def _placeholder(name: str) -> bytes:
    """Used only when a photo cannot be downloaded: a quiet tile, no fake food."""
    image = Image.new("RGB", PHOTO_SIZE, (241, 244, 239))
    draw = ImageDraw.Draw(image)
    draw.rectangle([0, PHOTO_SIZE[1] - 8, PHOTO_SIZE[0], PHOTO_SIZE[1]], fill=(47, 107, 79))
    buffer = BytesIO()
    image.save(buffer, "PNG")
    return buffer.getvalue()
