from typing import Iterable, Optional

VALID_USER_DIETS = {"veg", "jain", "eggetarian", "nonveg"}
VALID_DISH_VEG_TYPES = {"veg", "egg", "nonveg"}

# Map common spelling variations to canonical dataset allergen keys
ALLERGEN_ALIASES = {
    "peanut": "peanut",
    "peanuts": "peanut",
    "groundnut": "peanut",
    "groundnuts": "peanut",
    "dairy": "dairy",
    "milk": "dairy",
    "lactose": "dairy",
    "egg": "egg",
    "eggs": "egg",
    "gluten": "gluten",
    "wheat": "gluten",
    "soy": "soy",
    "soya": "soy",
    "soybean": "soy",
    "tree_nut": "tree_nut",
    "tree_nuts": "tree_nut",
    "treenut": "tree_nut",
    "treenuts": "tree_nut",
    "nuts": "tree_nut",
    "shellfish": "shellfish",
    "prawn": "shellfish",
    "prawns": "shellfish",
    "shrimp": "shellfish",
}


def normalize_allergen(value: str) -> str:
    cleaned = value.strip().lower().replace("-", "_").replace(" ", "_")
    return ALLERGEN_ALIASES.get(cleaned, cleaned)


def normalize_allergen_list(values: Optional[Iterable[str]]) -> list[str]:
    if not values:
        return []
    seen: list[str] = []
    for v in values:
        if not isinstance(v, str) or not v.strip():
            continue
        norm = normalize_allergen(v)
        if norm not in seen:
            seen.append(norm)
    return seen


def is_diet_compatible(user_diet: str, dish_veg_type: str, jain_friendly: bool) -> bool:
    """
    Explicit dietary compatibility rules:
    - veg: only veg dishes
    - jain: only veg dishes with jain_friendly == True
    - eggetarian: veg and egg dishes
    - nonveg: veg, egg, and nonveg dishes
    """
    if user_diet not in VALID_USER_DIETS or dish_veg_type not in VALID_DISH_VEG_TYPES:
        return False
    if user_diet == "veg":
        return dish_veg_type == "veg"
    if user_diet == "jain":
        return dish_veg_type == "veg" and bool(jain_friendly)
    if user_diet == "eggetarian":
        return dish_veg_type in ("veg", "egg")
    if user_diet == "nonveg":
        return dish_veg_type in ("veg", "egg", "nonveg")
    return False


def has_allergen_conflict(user_allergens: Optional[Iterable[str]], dish_allergens: Optional[Iterable[str]]) -> bool:
    """
    Conservative allergen check:
    - If user has declared allergens and dish_allergens is None (missing metadata), treat as unsafe (True).
    - If any normalized user allergen is in normalized dish allergens, return True.
    """
    norm_user = set(normalize_allergen_list(user_allergens))
    if not norm_user:
        return False
    if dish_allergens is None:
        return True
    norm_dish = set(normalize_allergen_list(dish_allergens))
    return bool(norm_user & norm_dish)
