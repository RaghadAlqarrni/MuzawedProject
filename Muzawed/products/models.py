from main.security import RandomName, validate_image
from django.db import models

# Create your models here.

from django.db import models

from accounts.models import SupplierProfile
from supplier.models import City

class Product(models.Model):
    class Unit(models.TextChoices):
        UNIT = 'unit', 'حبة'
        KG = 'kg', 'كيلو'
        CARTON = 'carton', 'كرتون'
        BOX = 'box', 'صندوق'
        LITER = 'liter', 'للتر'
        PACKET = 'packet', 'بالعبوة'
        SET = 'set', 'بالمجموعة'
        POUND = 'pound', 'بالرطل'
        BAG = 'bag', 'بالكيس'

    class ProductCategory(models.TextChoices):
        AGRICULTURAL_PRODUCTS = 'agricultural', 'المنتجات الزراعية'
        PROCESSED_FOOD = 'processed', 'المنتجات الغذائية المصنعة'
        INDUSTRIAL_PRODUCTS = 'industrial', 'المنتجات الصناعية'
        SPECIAL_PRODUCTS = 'special', 'المنتجات الخاصة'
        MISCELLANEOUS = 'miscellaneous', 'منتجات متنوعة'

    class AgriculturalSubcategory(models.TextChoices):
        GRAINS = 'grains', 'الحبوب'
        LEGUMES = 'legumes', 'البقوليات'
        VEGETABLES = 'vegetables', 'الخضروات'
        FRUITS = 'fruits', 'الفواكه'
        HERBS = 'herbs', 'الأعشاب'

    class ProcessedFoodSubcategory(models.TextChoices):
        BEVERAGES = 'beverages', 'المشروبات'
        DAIRY_PRODUCTS = 'dairy_products', 'الألبان ومشتقاتها'
        SWEETS_AND_BAKERY = 'sweets_and_bakery', 'الحلويات والمخبوزات'
        MEAT_PRODUCTS = 'meat_products', 'منتجات لحوم'  
        FROZEN_FOODS = 'frozen_foods', 'أطعمة مجمدة'  

    class IndustrialSubcategory(models.TextChoices):
        CANNED_GOODS = 'canned_goods', 'المعلبات'
        SPICES_AND_HERBS = 'spices_and_herbs', 'التوابل والبهارات'

    class SpecialProductsSubcategory(models.TextChoices):
        ORGANIC = 'organic', 'عضوية'
        GLUTEN_FREE = 'gluten_free', 'خالية من الجلوتين'

    class MiscellaneousSubcategory(models.TextChoices):
        HONEY_AND_OILS = 'honey_and_oils', 'عسل وزيوت'
        OTHER = 'other', 'غير ذلك'
    
    PRICE_UNIT_LABELS = {
        "unit": "للحبة", "kg": "للكيلو", "carton": "للكرتون", "box": "للصندوق", "liter": "للتر",
        "packet": "للعبوة", "set": "للمجموعة", "pound": "للرطل", "bag": "للكيس",
    }

    @property
    def price_unit(self):
        """How the price reads after the amount, e.g. "6.50 ريال للكيلو"."""
        return self.PRICE_UNIT_LABELS.get(self.unit, "")

    @staticmethod
    def get_subcategories(category):
        if category == Product.ProductCategory.AGRICULTURAL_PRODUCTS:
            return [choice for choice in Product.AgriculturalSubcategory.choices]
        elif category == Product.ProductCategory.PROCESSED_FOOD:
            return [choice for choice in Product.ProcessedFoodSubcategory.choices]
        elif category == Product.ProductCategory.INDUSTRIAL_PRODUCTS:
            return [choice for choice in Product.IndustrialSubcategory.choices]
        elif category == Product.ProductCategory.SPECIAL_PRODUCTS:
            return [choice for choice in Product.SpecialProductsSubcategory.choices]
        elif category == Product.ProductCategory.MISCELLANEOUS:
            return [choice for choice in Product.MiscellaneousSubcategory.choices]
        return []
    # supplier = models.ForeignKey(Supplier, on_delete=models.CASCADE)
    name = models.CharField(max_length=255)
    description = models.TextField(blank=True)  
    price = models.DecimalField(max_digits=10, decimal_places=2)
    stock = models.IntegerField()
    image = models.ImageField(upload_to=RandomName('product-img'), validators=[validate_image], blank=True)
    min_stock_alert = models.IntegerField(default=0)
    min_order_quantity = models.IntegerField(default=1)  
    unit = models.CharField(max_length=20, choices=Unit.choices)
    category = models.CharField(max_length=20, choices=ProductCategory.choices)
    subcategory = models.CharField(max_length=20, choices=[]) 
    City = models.ForeignKey(City, related_name="products", on_delete=models.CASCADE,blank=True)

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def get_subcategory_display(self):
        if self.category == self.ProductCategory.AGRICULTURAL_PRODUCTS:
            return self.AgriculturalSubcategory(self.subcategory).label
        elif self.category == self.ProductCategory.PROCESSED_FOOD:
            return self.ProcessedFoodSubcategory(self.subcategory).label
        elif self.category == self.ProductCategory.INDUSTRIAL_PRODUCTS:
            return self.IndustrialSubcategory(self.subcategory).label
        elif self.category == self.ProductCategory.SPECIAL_PRODUCTS:
            return self.SpecialProductsSubcategory(self.subcategory).label
        elif self.category == self.ProductCategory.MISCELLANEOUS:
            return self.MiscellaneousSubcategory(self.subcategory).label
        return self.subcategory
    
    
    def get_related_products(self, supplier_id):
        """
        Gets related products from a specific supplier, same city, and same category,
        excluding the current product.

        Args:
            supplier_id (int): The ID of the supplier to find related products for.
        """

        try:
            supplier = SupplierProfile.objects.get(pk=supplier_id)
        except SupplierProfile.DoesNotExist:
            return Product.objects.none()  

        
        products = Product.objects.filter(City__id=self.City.id, City__suppliers=supplier).exclude(pk=self.pk) 
        return products
       

class CategoryImage(models.Model):
    category_name = models.CharField(
        max_length=50,
        unique=True,
        choices=[(tag.value, tag.label) for tag in Product.ProductCategory],
    )  # Match ProductCategory choices
    image = models.ImageField(
        upload_to="category_images/", null=True, blank=True
    )  # Default image for the category

    def __str__(self):
        return self.category_name
