from django.db import models # type: ignore
from decimal import Decimal

from django.contrib.auth.models import User # type: ignore
from django.core.exceptions import ValidationError # type: ignore
from django.core.validators import MaxValueValidator, MinValueValidator # type: ignore
from django.utils import timezone # type: ignore

def percent_field(help_text):
    return models.DecimalField(
        max_digits=4, decimal_places=1, null=True, blank=True,
        validators=[MinValueValidator(Decimal('0')), MaxValueValidator(Decimal('100'))],
        help_text=help_text,
    )


def gravity_field():
    return models.DecimalField(
        max_digits=5, decimal_places=3, null=True, blank=True,
        validators=[MinValueValidator(Decimal('0.990')), MaxValueValidator(Decimal('1.200'))],
    )


def check_fg_not_above_og(og, fg, fg_field):
    """Raise on the FG field when both gravities are set and FG is higher."""
    if og is not None and fg is not None and fg > og:
        raise ValidationError({fg_field: 'Final gravity can’t be higher than original gravity.'})


def check_ranges(obj, ranges):
    """Raise on each max field that is lower than its min (both set)."""
    errors = {}
    for low, high, message in ranges:
        lo, hi = getattr(obj, low), getattr(obj, high)
        if lo is not None and hi is not None and lo > hi:
            errors[high] = message
    if errors:
        raise ValidationError(errors)


ABV_FACTOR = 131.25


def abv(og, fg):
    """ABV from original and final gravity, or None if either is missing."""
    if og and fg:
        return round((float(og) - float(fg)) * ABV_FACTOR, 2)
    return None


class Hop(models.Model):
    BITTERING, AROMA, DUAL = 'bittering', 'aroma', 'dual'
    PURPOSE_CHOICES = [(BITTERING, 'Bittering'), (AROMA, 'Aroma'), (DUAL, 'Dual purpose')]

    name = models.CharField(max_length=200, unique=True)
    description = models.TextField(blank=True)
    alpha_acid_min = percent_field('Typical low end of alpha acid, in %.')
    alpha_acid_max = percent_field('Typical high end of alpha acid, in %.')
    origin = models.CharField(max_length=100, blank=True)
    purpose = models.CharField(max_length=20, choices=PURPOSE_CHOICES, blank=True)
    # A self link is two-way by default: adding Galaxy to Citra also adds Citra to Galaxy.
    substitutes = models.ManyToManyField('self', blank=True)

    class Meta:
        ordering = ['name']

    def clean(self):
        check_ranges(self, [('alpha_acid_min', 'alpha_acid_max', 'Max alpha acid can’t be lower than min.')])

    def __str__(self):
        return f"{self.name}"

class Grain(models.Model):
    BASE, SPECIALTY, ADJUNCT = 'base', 'specialty', 'adjunct'
    GRAIN_TYPE_CHOICES = [(BASE, 'Base malt'), (SPECIALTY, 'Specialty malt'), (ADJUNCT, 'Adjunct grain')]

    name = models.CharField(max_length=200, unique=True)
    description = models.TextField(blank=True)
    color_lovibond = models.DecimalField(
        max_digits=5, decimal_places=1, null=True, blank=True,
        validators=[MinValueValidator(Decimal('0'))], help_text='Color in °L.',
    )
    potential_gravity = models.DecimalField(
        max_digits=4, decimal_places=3, null=True, blank=True,
        validators=[MinValueValidator(Decimal('1')), MaxValueValidator(Decimal('1.050'))],
        help_text='Gravity of 1 lb in 1 gallon of water, e.g. 1.037.',
    )
    grain_type = models.CharField(max_length=20, choices=GRAIN_TYPE_CHOICES, blank=True)

    class Meta:
        ordering = ['name']

    def __str__(self):
        return f"{self.name}"

class Adjunct(models.Model):
    SUGAR, FRUIT, SPICE, OTHER = 'sugar', 'fruit', 'spice', 'other'
    ADJUNCT_TYPE_CHOICES = [(SUGAR, 'Sugar'), (FRUIT, 'Fruit'), (SPICE, 'Spice'), (OTHER, 'Other')]

    name = models.CharField(max_length=200, unique=True)
    description = models.TextField(blank=True)
    adjunct_type = models.CharField(max_length=20, choices=ADJUNCT_TYPE_CHOICES, blank=True)
    fermentable = models.BooleanField(null=True, blank=True)

    class Meta:
        ordering = ['name']

    def __str__(self):
        return f"{self.name}"

class Yeast(models.Model):
    LOW, MEDIUM, HIGH = 'low', 'medium', 'high'
    FLOCCULATION_CHOICES = [(LOW, 'Low'), (MEDIUM, 'Medium'), (HIGH, 'High')]
    DRY, LIQUID = 'dry', 'liquid'
    FORM_CHOICES = [(DRY, 'Dry'), (LIQUID, 'Liquid')]

    name = models.CharField(max_length=200, unique=True)
    description = models.TextField(blank=True)
    attenuation_min = percent_field('Typical low end of apparent attenuation, in %.')
    attenuation_max = percent_field('Typical high end of apparent attenuation, in %.')
    temp_min = models.PositiveSmallIntegerField(null=True, blank=True, help_text='Lowest fermentation temperature, in °F.')
    temp_max = models.PositiveSmallIntegerField(null=True, blank=True, help_text='Highest fermentation temperature, in °F.')
    flocculation = models.CharField(max_length=10, choices=FLOCCULATION_CHOICES, blank=True)
    alcohol_tolerance = percent_field('Approximate alcohol tolerance, in % ABV.')
    form = models.CharField(max_length=10, choices=FORM_CHOICES, blank=True)

    class Meta:
        ordering = ['name']

    def clean(self):
        check_ranges(self, [
            ('attenuation_min', 'attenuation_max', 'Max attenuation can’t be lower than min.'),
            ('temp_min', 'temp_max', 'Max temperature can’t be lower than min.'),
        ])

    def __str__(self):
        return f"{self.name}"

class Recipe(models.Model):
    BEER = 'beer'
    MEAD = 'mead'
    CIDER = 'cider'
    OTHER = 'other'

    BREW_TYPE_CHOICES = [
        (BEER, 'Beer'),
        (MEAD, 'Mead'),
        (CIDER, 'Cider'),
        (OTHER, 'Other')
    ]

    name = models.CharField(max_length=200)
    brew_type = models.CharField(max_length=20, choices=BREW_TYPE_CHOICES, default=BEER)
    target_gravity = gravity_field()
    target_final_gravity = gravity_field()
    batch_size = models.DecimalField(
        max_digits=6, decimal_places=2, null=True, blank=True,
        validators=[MinValueValidator(Decimal('0.01'))],
    )
    batch_unit = models.CharField(max_length=3, choices=[('gal', 'gal'), ('L', 'L')], default='gal')
    efficiency = models.DecimalField(
        max_digits=4, decimal_places=1, null=True, blank=True, default=Decimal('72'),
        validators=[MinValueValidator(Decimal('1')), MaxValueValidator(Decimal('100'))],
        help_text='How much of the grain’s sugar you usually extract. 72% is typical.',
    )
    boil_time = models.PositiveSmallIntegerField(
        null=True, blank=True, default=60, help_text='Minutes. Used for the IBU estimate.',
    )
    style = models.CharField(max_length=100, blank=True)
    description = models.TextField(blank=True)
    notes = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    owner = models.ForeignKey(User, on_delete=models.CASCADE, related_name='recipes')
    yeast = models.ForeignKey(Yeast, on_delete=models.SET_NULL, null=True, blank=True)
    yeast_amount = models.DecimalField(
        max_digits=5, decimal_places=2, null=True, blank=True,
        validators=[MinValueValidator(Decimal('0.01'))],
        help_text='Number of packets or vials.',
    )

    @property
    def yeast_quantity(self):
        """e.g. '1 pack' or '1.5 packs'; empty when no amount is set."""
        if self.yeast_amount is None:
            return ''
        amount = format_amount(self.yeast_amount)
        return f"{amount} pack" if self.yeast_amount == 1 else f"{amount} packs"

    @property
    def batch_size_display(self):
        """e.g. '5 gal' or '19 L'; empty when no size is set."""
        if self.batch_size is None:
            return ''
        return f"{format_amount(self.batch_size)} {self.batch_unit}"

    @property
    def next_batch_number(self):
        """One more than the highest batch number logged for this recipe."""
        highest = self.sessions.aggregate(models.Max('batch_number'))['batch_number__max']
        return (highest or 0) + 1

    def clean(self):
        check_fg_not_above_og(self.target_gravity, self.target_final_gravity, 'target_final_gravity')

    @property
    def abv(self):
        return abv(self.target_gravity, self.target_final_gravity)
    
    def __str__(self):
        return self.name
    
def format_amount(amount):
    """Show 1.00 as '1' and 1.50 as '1.5'."""
    return f"{amount.normalize():f}"


class LineItemQuantityMixin:
    """Formatted amount + unit for recipe line items, e.g. '1.5 oz'."""

    @property
    def quantity(self):
        amount = format_amount(self.amount)
        if self.unit == 'each':
            return amount
        return f"{amount} {self.get_unit_display()}"


def positive_amount_field():
    return models.DecimalField(
        max_digits=7, decimal_places=2,
        validators=[MinValueValidator(Decimal('0.01'))],
    )


class RecipeHop(LineItemQuantityMixin, models.Model):
    OZ, G = 'oz', 'g'
    UNIT_CHOICES = [(OZ, 'oz'), (G, 'g')]

    BOIL, WHIRLPOOL, DRY_HOP = 'boil', 'whirlpool', 'dry_hop'
    USE_CHOICES = [(BOIL, 'Boil'), (WHIRLPOOL, 'Whirlpool'), (DRY_HOP, 'Dry hop')]

    recipe = models.ForeignKey(Recipe, on_delete=models.CASCADE, related_name='hop_additions')
    hop = models.ForeignKey(Hop, on_delete=models.PROTECT)
    amount = positive_amount_field()
    unit = models.CharField(max_length=10, choices=UNIT_CHOICES, default=OZ)
    use = models.CharField(max_length=20, choices=USE_CHOICES, default=BOIL)
    time = models.PositiveIntegerField(
        null=True, blank=True,
        help_text='Minutes for boil and whirlpool additions, days for dry hops.',
    )

    class Meta:
        ordering = ['pk']

    @property
    def time_unit(self):
        return 'days' if self.use == self.DRY_HOP else 'min'

    @property
    def schedule(self):
        """e.g. 'Boil, 60 min', 'Dry hop, 3 days' or 'Whirlpool'."""
        text = self.get_use_display()
        if self.time is not None:
            text += f", {self.time} {self.time_unit}"
        return text

    def schedule_key(self):
        """Sort key for a hop schedule: boil, then whirlpool, then dry hop;
        longest time first within each (60 min before 15 min)."""
        use_order = [use for use, _ in self.USE_CHOICES]
        return (use_order.index(self.use), -(self.time or 0), self.pk or 0)

    def __str__(self):
        return f"{self.quantity} {self.hop} ({self.schedule})"


class RecipeGrain(LineItemQuantityMixin, models.Model):
    LB, OZ, KG, G = 'lb', 'oz', 'kg', 'g'
    UNIT_CHOICES = [(LB, 'lb'), (OZ, 'oz'), (KG, 'kg'), (G, 'g')]

    recipe = models.ForeignKey(Recipe, on_delete=models.CASCADE, related_name='grain_bill')
    grain = models.ForeignKey(Grain, on_delete=models.PROTECT)
    amount = positive_amount_field()
    unit = models.CharField(max_length=10, choices=UNIT_CHOICES, default=LB)

    class Meta:
        ordering = ['pk']

    def __str__(self):
        return f"{self.quantity} {self.grain}"


class RecipeAdjunct(LineItemQuantityMixin, models.Model):
    UNIT_CHOICES = [
        ('lb', 'lb'), ('oz', 'oz'), ('kg', 'kg'), ('g', 'g'),
        ('gal', 'gal'), ('l', 'L'), ('tsp', 'tsp'), ('tbsp', 'tbsp'),
        ('each', 'each'),
    ]

    MASH, BOIL, PRIMARY, SECONDARY, BOTTLING = 'mash', 'boil', 'primary', 'secondary', 'bottling'
    ADDED_WHEN_CHOICES = [
        (MASH, 'Mash'), (BOIL, 'Boil'), (PRIMARY, 'Primary'),
        (SECONDARY, 'Secondary'), (BOTTLING, 'Bottling'),
    ]

    recipe = models.ForeignKey(Recipe, on_delete=models.CASCADE, related_name='adjunct_additions')
    adjunct = models.ForeignKey(Adjunct, on_delete=models.PROTECT)
    amount = positive_amount_field()
    unit = models.CharField(max_length=10, choices=UNIT_CHOICES, default='lb')
    added_when = models.CharField(max_length=20, choices=ADDED_WHEN_CHOICES, default=BOIL)

    class Meta:
        ordering = ['pk']

    def __str__(self):
        return f"{self.quantity} {self.adjunct} ({self.get_added_when_display()})"


class BrewSession(models.Model):
    FERMENTING = 'fermenting'
    CONDITIONING = 'conditioning'
    READY = 'ready'
    ARCHIVED = 'archived'

    STATUS_CHOICES = [
        (FERMENTING, 'Fermenting'),
        (CONDITIONING, 'Conditioning'),
        (READY, 'Ready'),
        (ARCHIVED, 'Archived')
    ]

    recipe = models.ForeignKey(Recipe, on_delete=models.CASCADE, related_name='sessions')
    batch_number = models.PositiveIntegerField(default=1)
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default=FERMENTING)
    brew_date = models.DateField()
    original_gravity = gravity_field()
    final_gravity = gravity_field()
    notes = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    # When the batch entered its current status. Kept up to date by save().
    status_changed_at = models.DateTimeField(default=timezone.now, editable=False)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=['recipe', 'batch_number'], name='unique_batch_number_per_recipe'),
        ]

    def clean(self):
        check_fg_not_above_og(self.original_gravity, self.final_gravity, 'final_gravity')

    def save(self, *args, **kwargs):
        if self.pk is not None:
            stored_status = (
                BrewSession.objects.filter(pk=self.pk).values_list('status', flat=True).first()
            )
            if stored_status is not None and stored_status != self.status:
                self.status_changed_at = timezone.now()
                update_fields = kwargs.get('update_fields')
                if update_fields is not None and 'status_changed_at' not in update_fields:
                    kwargs['update_fields'] = [*update_fields, 'status_changed_at']
        super().save(*args, **kwargs)

    @property
    def abv(self):
        return abv(self.original_gravity, self.final_gravity)

    def days_since_brewed(self, today=None):
        """0 on brew day; negative for a batch planned in the future."""
        return ((today or timezone.localdate()) - self.brew_date).days

    def days_in_status(self, today=None):
        return ((today or timezone.localdate()) - timezone.localdate(self.status_changed_at)).days

    # Template-friendly versions of the above (templates can't pass `today`).
    brew_day = property(days_since_brewed)
    status_days = property(days_in_status)

    @property
    def next_status(self):
        """The status a batch usually moves to next, or None once archived."""
        order = [value for value, _ in self.STATUS_CHOICES]
        index = order.index(self.status)
        return order[index + 1] if index + 1 < len(order) else None

    @property
    def next_status_label(self):
        return dict(self.STATUS_CHOICES).get(self.next_status, '')

    def __str__(self):
        return f"{self.recipe.name} - Batch #{self.batch_number}"
