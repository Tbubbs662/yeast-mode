"""Recipe estimates: OG, FG, ABV, IBU (Tinseth) and SRM (Morey).

Each value is None when the recipe lacks the data to compute it, so a
missing ingredient property never shows up as a misleading number.
"""
import math
from decimal import Decimal

from .models import RecipeHop, abv

LITRES_PER_GALLON = 3.785411784
GRAMS_PER_LB = 453.59237
GRAMS_PER_OZ = 28.349523125

GALLONS = {'gal': 1, 'L': 1 / LITRES_PER_GALLON}
POUNDS = {'lb': 1, 'oz': GRAMS_PER_OZ / GRAMS_PER_LB, 'kg': 1000 / GRAMS_PER_LB, 'g': 1 / GRAMS_PER_LB}
HOP_GRAMS = {'oz': GRAMS_PER_OZ, 'g': 1}


def _typical(low, high):
    """Average of a min/max pair, whichever one is set, or None."""
    values = [float(v) for v in (low, high) if v is not None]
    return sum(values) / len(values) if values else None


def _round(value, places):
    return None if value is None else Decimal(value).quantize(Decimal(1).scaleb(-places))


def _original_gravity(recipe, gallons, grains, adjuncts):
    if gallons is None or recipe.efficiency is None or not grains:
        return None
    if any(g.grain.potential_gravity is None for g in grains):
        return None
    # shortcut: fermentable adjuncts have no gravity data yet, so OG is unknown with them.
    if any(a.adjunct.fermentable for a in adjuncts):
        return None
    points = sum(
        float(g.amount) * POUNDS[g.unit] * (float(g.grain.potential_gravity) - 1) * 1000 for g in grains
    )
    return 1 + points * float(recipe.efficiency) / 100 / gallons / 1000


def _final_gravity(recipe, og):
    if og is None or recipe.yeast is None:
        return None
    attenuation = _typical(recipe.yeast.attenuation_min, recipe.yeast.attenuation_max)
    if attenuation is None:
        return None
    return 1 + (og - 1) * (1 - attenuation / 100)


def _ibu(recipe, og, gallons, hops):
    if og is None or gallons is None:
        return None
    litres = gallons * LITRES_PER_GALLON
    total = 0.0
    for addition in hops:
        if addition.use != RecipeHop.BOIL:
            continue  # whirlpool and dry-hop additions add nothing
        alpha = _typical(addition.hop.alpha_acid_min, addition.hop.alpha_acid_max)
        minutes = addition.time if addition.time is not None else recipe.boil_time
        if alpha is None or minutes is None:
            return None
        utilization = 1.65 * 0.000125 ** (og - 1) * (1 - math.exp(-0.04 * minutes)) / 4.15
        grams = float(addition.amount) * HOP_GRAMS[addition.unit]
        total += utilization * alpha / 100 * grams * 1000 / litres
    return round(total)


def _srm(gallons, grains):
    if gallons is None or not grains or any(g.grain.color_lovibond is None for g in grains):
        return None
    mcu = sum(float(g.amount) * POUNDS[g.unit] * float(g.grain.color_lovibond) for g in grains) / gallons
    return 1.4922 * mcu ** 0.6859


def recipe_estimates(recipe):
    """Estimates for a saved recipe and its saved ingredients."""
    # .all() so a view's prefetched ingredient lists are reused.
    return estimates_for(
        recipe, list(recipe.grain_bill.all()), list(recipe.hop_additions.all()), list(recipe.adjunct_additions.all()),
    )


def estimates_for(recipe, grains, hops, adjuncts):
    """Estimated og, fg, abv, ibu and srm; None where unknown.

    Takes plain lists of (possibly unsaved) RecipeGrain, RecipeHop and
    RecipeAdjunct objects, so the recipe form can estimate unsaved edits.
    """
    gallons = None if recipe.batch_size is None else float(recipe.batch_size) * GALLONS[recipe.batch_unit]

    og = _original_gravity(recipe, gallons, grains, adjuncts)
    fg = _final_gravity(recipe, og)
    og_rounded, fg_rounded = _round(og, 3), _round(fg, 3)
    return {
        'og': og_rounded,
        'fg': fg_rounded,
        'abv': abv(og_rounded, fg_rounded),
        'ibu': _ibu(recipe, og, gallons, hops),
        'srm': _round(_srm(gallons, grains), 1),
    }
