from django.db import models

from django.utils import timezone


class Menu(models.Model):
    ENTREE, PLAT, DESSERT, BOISSON = 'entree', 'plat', 'dessert', 'boisson'
    CATEGORY_CHOICES = [(ENTREE, 'Entrée'), (PLAT, 'Plat'), (DESSERT, 'Dessert'), (BOISSON, 'Boisson')]

    hotel = models.ForeignKey('gestion_hotel.Hotel', null=True, blank=True, on_delete=models.CASCADE,
                              related_name='menus', verbose_name='hôtel')
    date = models.DateField(default=timezone.localdate)
    name = models.CharField('nom du plat', max_length=150)
    category = models.CharField('type', max_length=10, choices=CATEGORY_CHOICES, default=PLAT)
    description = models.TextField(blank=True)
    price = models.DecimalField('prix', max_digits=7, decimal_places=2, default=0)
    image = models.ImageField('image du plat', upload_to='repas/menus/', blank=True)

    class Meta:
        ordering = ['-date', 'category', 'name']

    def __str__(self):
        return f'{self.name} ({self.date:%d/%m/%Y})'


class StockProduct(models.Model):
    LEGUMES, FRUITS, VIANDE = 'legumes', 'fruits', 'viande'
    CATEGORY_CHOICES = [(LEGUMES, 'Légumes'), (FRUITS, 'Fruits'), (VIANDE, 'Viande'),
                        ('poisson', 'Poisson'), ('laitier', 'Produits laitiers et œufs'),
                        ('epicerie', 'Épicerie sèche'), ('boissons', 'Boissons'), ('pain', 'Boulangerie'),
                        ('autre', 'Autre')]
    CATEGORY_ICONS = {'legumes': 'bi-tree', 'fruits': 'bi-apple', 'viande': 'bi-fire', 'poisson': 'bi-water',
                      'laitier': 'bi-egg', 'epicerie': 'bi-basket', 'boissons': 'bi-cup-straw',
                      'pain': 'bi-cake2', 'autre': 'bi-box-seam'}
    UNIT_CHOICES = [('kg', 'kg'), ('l', 'litre'), ('piece', 'pièce')]

    hotel = models.ForeignKey('gestion_hotel.Hotel', null=True, blank=True, on_delete=models.CASCADE,
                              related_name='stock', verbose_name='hôtel')
    name = models.CharField('produit', max_length=100)
    category = models.CharField('catégorie', max_length=10, choices=CATEGORY_CHOICES)
    quantity = models.DecimalField('quantité', max_digits=8, decimal_places=2)
    unit = models.CharField('unité', max_length=5, choices=UNIT_CHOICES, default='kg')
    threshold = models.DecimalField('seuil d\'alerte', max_digits=8, decimal_places=2, default=5)
    image = models.ImageField('image du produit', upload_to='repas/stock/', blank=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['category', 'name']

    def __str__(self):
        return self.name

    @property
    def is_low(self):
        return self.quantity <= self.threshold

    @property
    def icon(self):
        return self.CATEGORY_ICONS.get(self.category, 'bi-box-seam')

    @property
    def level(self):
        """Remplissage en % par rapport à deux fois le seuil d'alerte (pour la jauge)."""
        full = (self.threshold or 1) * 2
        return max(0, min(100, int(self.quantity * 100 / full)))
