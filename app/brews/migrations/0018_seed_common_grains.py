"""Seed common grains from maltster spec sheets (issue #130).

Grains are matched by name: missing ones are created, and on one that already
exists only blank fields are filled, so the 16 grains seeded before and any
user edits are kept. Safe to re-run.
"""

from decimal import Decimal

from django.db import migrations

# Colour: midpoint of the printed °L/SRM range (1 decimal under 10 °L, whole number above).
# Potential gravity: 1 + extract% x 0.0004621 (fine grind, dry basis), 3 decimals.
# name: (color_lovibond, potential_gravity, grain_type, description)  # source
GRAINS = {
    'Pale Ale Malt': ('3.5', '1.037', 'base', 'Slightly darker, maltier base malt than 2-Row.'),  # Briess Pale Ale Malt
    'Golden Promise': ('2.5', '1.037', 'base', 'Scottish base malt, sweet and clean.'),  # Simpsons Finest Pale Ale Golden Promise
    'Rye Malt': ('3.1', '1.037', 'base', 'Spicy, bready malt for rye beers.'),  # Weyermann Roggenmalz hell
    'Smoked Malt': ('2.8', '1.036', 'base', 'Beechwood-smoked malt for Rauchbier.'),  # Weyermann Buchenrauch-Gerstenmalz
    'Acidulated Malt': ('1.6', '1.027', 'specialty', 'Lowers mash pH; use a few percent.'),  # Weyermann Sauermalz; potential is a typical value, not from the maltster
    'Melanoidin Malt': ('27', '1.035', 'specialty', 'Rich, honeyed malt flavor and red hue.'),  # Weyermann Melanoidinmalz
    'Crystal Rye Malt': ('66', '1.034', 'specialty', 'Caramel and spicy rye notes.'),  # Weyermann CARARYE
    'Dehusked Black Malt': ('434', '1.030', 'specialty', 'Deep color with little harsh roast.'),  # Weyermann CARAFA Spezial Typ 2
    'Chocolate Wheat Malt': ('396', '1.030', 'specialty', 'Roasted wheat for dark color and coffee notes.'),  # Weyermann Weizenröstmalz
    'Crystal 20L': ('20', '1.035', 'specialty', 'Light caramel sweetness and golden color.'),  # Briess Caramel Malt 20L
    'Crystal 30L': ('30', '1.036', 'specialty', 'Light caramel and honey notes.'),  # Briess Caramel Malt 30L
    'Crystal 80L': ('80', '1.035', 'specialty', 'Toffee and burnt sugar, deep amber color.'),  # Briess Caramel Malt 80L
    'Crystal 90L': ('90', '1.035', 'specialty', 'Dark caramel and raisin notes.'),  # Briess Caramel Malt 90L
    'Honey Malt': ('19', '1.037', 'specialty', 'Intensely sweet, honey-like malt.'),  # Gambrinus Honey Malt; potential is a typical value, not from the maltster
    'Brown Malt': ('51', '1.034', 'specialty', 'Dry, biscuity roast for porters.'),  # Crisp Brown Malt (ASBC)
    'Amber Malt': ('24', '1.032', 'specialty', 'Toasty, dry malt for English ales.'),  # Simpsons Amber Malt (ASBC)
    'Pale Chocolate Malt': ('224', '1.032', 'specialty', 'Milder chocolate and coffee notes.'),  # Simpsons Pale Chocolate (ASBC)
    'Torrified Wheat': ('1.9', '1.038', 'adjunct', 'Puffed wheat that helps head retention.'),  # Simpsons Torrefied Wheat (color max)
    'Malted Oats': ('2.1', '1.027', 'specialty', 'Silky body with a light oat flavor.'),  # Simpsons Malted Oats (color max)
    'Flaked Barley': ('1.8', '1.035', 'adjunct', 'Adds body and head retention.'),  # Briess Brewers Barley Flakes
    'Flaked Corn': ('0.8', '1.037', 'adjunct', 'Lightens body and flavor.'),  # Briess Brewers Yellow Corn Flakes
    'Flaked Rice': ('1.0', '1.030', 'adjunct', 'Lightens body for crisp, dry beers.'),  # Briess Brewers Brown Rice Flakes
    'Flaked Rye': ('2.0', '1.033', 'adjunct', 'Spicy rye flavor and an oily body.'),  # Briess Brewers Rye Flakes
    'Flaked Wheat': ('2.0', '1.032', 'adjunct', 'Haze and body for wits and hazy IPAs.'),  # Briess Brewers Red Wheat Flakes
    'Rice Hulls': ('0.0', '1.000', 'adjunct', 'Not fermentable; helps lautering.'),  # Briess Rice Hulls; no extract, so 1.000
}
FIELDS = ('color_lovibond', 'potential_gravity', 'grain_type', 'description')


def seed_grains(apps, schema_editor):
    Grain = apps.get_model('brews', 'Grain')
    for name, (color, potential, grain_type, description) in GRAINS.items():
        fields = dict(zip(FIELDS, (Decimal(color), Decimal(potential), grain_type, description)))
        grain, created = Grain.objects.get_or_create(name=name, defaults=fields)
        if created:
            continue
        changed = [f for f in FIELDS if getattr(grain, f) in (None, '')]
        for field in changed:
            setattr(grain, field, fields[field])
        if changed:
            grain.save(update_fields=changed)


class Migration(migrations.Migration):

    dependencies = [
        ('brews', '0017_seed_hops_and_substitutes'),
    ]

    operations = [
        migrations.RunPython(seed_grains, migrations.RunPython.noop),
    ]
