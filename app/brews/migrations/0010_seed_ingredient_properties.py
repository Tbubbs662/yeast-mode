"""Fill in typical brewing properties for the ingredients seeded in 0006.

Values are typical ranges; real numbers vary by harvest and lot. Ingredients
are matched by name, and only empty fields are filled, so anything a user has
already entered is kept. Safe to re-run.
"""

from decimal import Decimal as D

from django.db import migrations

# name: (alpha_acid_min, alpha_acid_max, origin, purpose)
HOPS = {
    'Cascade': (D('4.5'), D('7.0'), 'United States', 'aroma'),
    'Centennial': (D('9.5'), D('11.5'), 'United States', 'dual'),
    'Citra': (D('11.0'), D('13.0'), 'United States', 'aroma'),
    'Mosaic': (D('11.5'), D('13.5'), 'United States', 'dual'),
    'Simcoe': (D('12.0'), D('14.0'), 'United States', 'dual'),
    'Amarillo': (D('8.0'), D('11.0'), 'United States', 'aroma'),
    'Chinook': (D('12.0'), D('14.0'), 'United States', 'dual'),
    'Columbus (CTZ)': (D('14.0'), D('18.0'), 'United States', 'bittering'),
    'Magnum': (D('12.0'), D('14.0'), 'Germany', 'bittering'),
    'Galaxy': (D('13.0'), D('15.0'), 'Australia', 'aroma'),
    'Saaz': (D('3.0'), D('4.5'), 'Czech Republic', 'aroma'),
    'Hallertau Mittelfrüh': (D('3.0'), D('5.5'), 'Germany', 'aroma'),
    'Tettnang': (D('3.5'), D('5.5'), 'Germany', 'aroma'),
    'East Kent Goldings': (D('4.0'), D('6.0'), 'United Kingdom', 'aroma'),
    'Fuggle': (D('3.5'), D('5.5'), 'United Kingdom', 'aroma'),
}
HOP_FIELDS = ('alpha_acid_min', 'alpha_acid_max', 'origin', 'purpose')

# name: (color_lovibond, potential_gravity, grain_type)
GRAINS = {
    '2-Row Pale Malt': (D('2'), D('1.037'), 'base'),
    'Pilsner Malt': (D('1.6'), D('1.037'), 'base'),
    'Maris Otter': (D('3'), D('1.038'), 'base'),
    'Munich Malt': (D('9'), D('1.035'), 'base'),
    'Vienna Malt': (D('3.5'), D('1.036'), 'base'),
    'Wheat Malt': (D('2'), D('1.038'), 'base'),
    'Carapils (Dextrin Malt)': (D('1.5'), D('1.033'), 'specialty'),
    'Crystal 10L': (D('10'), D('1.035'), 'specialty'),
    'Crystal 40L': (D('40'), D('1.034'), 'specialty'),
    'Crystal 60L': (D('60'), D('1.034'), 'specialty'),
    'Crystal 120L': (D('120'), D('1.033'), 'specialty'),
    'Biscuit Malt': (D('25'), D('1.035'), 'specialty'),
    'Chocolate Malt': (D('350'), D('1.032'), 'specialty'),
    'Roasted Barley': (D('300'), D('1.025'), 'specialty'),
    'Black Patent Malt': (D('500'), D('1.025'), 'specialty'),
    'Flaked Oats': (D('1'), D('1.033'), 'adjunct'),
}
GRAIN_FIELDS = ('color_lovibond', 'potential_gravity', 'grain_type')

# name: (attenuation_min, attenuation_max, temp_min °F, temp_max °F,
#        flocculation, alcohol_tolerance, form)
# Wine yeasts ferment to dryness, so attenuation and flocculation are left blank.
YEASTS = {
    'SafAle US-05': (D('78'), D('82'), 64, 72, 'medium', D('11'), 'dry'),
    'SafAle S-04': (D('72'), D('78'), 59, 68, 'high', D('11'), 'dry'),
    'LalBrew Nottingham': (D('77'), D('80'), 50, 72, 'high', D('14'), 'dry'),
    'White Labs WLP001 California Ale': (D('73'), D('80'), 68, 73, 'medium', D('12'), 'liquid'),
    'Wyeast 1056 American Ale': (D('73'), D('77'), 60, 72, 'medium', D('11'), 'liquid'),
    'SafLager W-34/70': (D('80'), D('84'), 48, 59, 'high', D('11'), 'dry'),
    'SafAle WB-06': (D('86'), D('90'), 64, 75, 'low', D('11'), 'dry'),
    'LalBrew Belle Saison': (D('86'), D('90'), 63, 95, 'low', D('15'), 'dry'),
    'Voss Kveik': (D('75'), D('82'), 68, 104, 'high', D('13'), 'dry'),
    'Lalvin EC-1118': (None, None, 50, 86, '', D('18'), 'dry'),
    'Lalvin 71B': (None, None, 59, 86, '', D('14'), 'dry'),
    'Lalvin D47': (None, None, 59, 68, '', D('14'), 'dry'),
    'Lalvin K1-V1116': (None, None, 50, 95, '', D('18'), 'dry'),
}
YEAST_FIELDS = (
    'attenuation_min', 'attenuation_max', 'temp_min', 'temp_max',
    'flocculation', 'alcohol_tolerance', 'form',
)

# name: (adjunct_type, fermentable)
ADJUNCTS = {
    'Honey': ('sugar', True),
    'Apple Juice': ('fruit', True),
    'Lactose': ('sugar', False),
    'Corn Sugar (Dextrose)': ('sugar', True),
    'Belgian Candi Sugar': ('sugar', True),
    'Brown Sugar': ('sugar', True),
    'Maple Syrup': ('sugar', True),
    'Raspberries': ('fruit', True),
    'Cherries': ('fruit', True),
    'Orange Peel': ('spice', False),
    'Coriander': ('spice', False),
    'Cinnamon': ('spice', False),
    'Vanilla Bean': ('spice', False),
    'Cacao Nibs': ('other', False),
    'Coffee': ('other', False),
    'Oak Chips': ('other', False),
}
ADJUNCT_FIELDS = ('adjunct_type', 'fermentable')


def fill_properties(apps, schema_editor):
    tables = [
        ('Hop', HOPS, HOP_FIELDS),
        ('Grain', GRAINS, GRAIN_FIELDS),
        ('Yeast', YEASTS, YEAST_FIELDS),
        ('Adjunct', ADJUNCTS, ADJUNCT_FIELDS),
    ]
    for model_name, values, fields in tables:
        model = apps.get_model('brews', model_name)
        for ingredient in model.objects.filter(name__in=values):
            changed = []
            for field, value in zip(fields, values[ingredient.name]):
                if getattr(ingredient, field) in (None, '') and value not in (None, ''):
                    setattr(ingredient, field, value)
                    changed.append(field)
            if changed:
                ingredient.save(update_fields=changed)


class Migration(migrations.Migration):

    dependencies = [
        ('brews', '0009_ingredient_brewing_properties'),
    ]

    operations = [
        # Reversing is a no-op: the schema migration's reverse drops the columns.
        migrations.RunPython(fill_properties, migrations.RunPython.noop),
    ]
