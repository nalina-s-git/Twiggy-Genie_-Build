
from app.data_loader import load_restaurants, load_dishes


class CommerceService:

    DIET_ALIASES = {
        "pure vegetarian": "pure_veg",
        "pure veg": "pure_veg",
        "vegetarian": "veg",
        "non-vegetarian": "nonveg",
        "non vegetarian": "nonveg",
        "non veg": "nonveg",
        "nonveg": "nonveg",
        "eggetarian": "eggetarian",
    }

    def __init__(self):
        self.restaurants = load_restaurants() or []
        self.dishes = load_dishes() or []

        self.dishes_by_restaurant = {}

        for dish in self.dishes:
            restaurant_id = dish.get("restaurant_id")
            if restaurant_id:
                self.dishes_by_restaurant.setdefault(
                    restaurant_id, []
                ).append(dish)

        print("\n--- COMMERCE DATA LOADED ---")
        print("TOTAL RESTAURANTS:", len(self.restaurants))
        print("TOTAL DISHES:", len(self.dishes))

        cities = sorted({
            str(r.get("city", "")).strip()
            for r in self.restaurants
            if r.get("city")
        })
        print("AVAILABLE CITIES:", cities)

    @staticmethod
    def normalize(value):
        if value is None:
            return ""

        if isinstance(value, (list, tuple, set)):
            value = " ".join(str(item) for item in value)

        return " ".join(str(value).strip().casefold().split())

    @staticmethod
    def normalize_city(city):
        normalized = CommerceService.normalize(city)

        aliases = {
            "bangalore": "bengaluru",
            "bengaluru": "bengaluru",
        }
        return aliases.get(normalized, normalized)

    @classmethod
    def extract_diet_filter(cls, *values):
        text = " ".join(
            str(value) for value in values if value
        ).casefold()

        text = " ".join(text.split())

        for phrase in sorted(
            cls.DIET_ALIASES,
            key=len,
            reverse=True
        ):
            if phrase in text:
                return cls.DIET_ALIASES[phrase]

        words = set(text.replace(",", " ").split())

        if "veg" in words:
            return "veg"

        return None

    @staticmethod
    def clean_search_text(query, diet=None):
        if not query:
            return ""

        text = str(query).casefold()

        removable_phrases = [
            "pure vegetarian",
            "pure veg",
            "non-vegetarian",
            "non vegetarian",
            "non veg",
            "nonveg",
            "vegetarian",
            "eggetarian",
            "restaurants",
            "restaurant",
            "find",
            "search",
            "show",
            "me",
            "in",
            "near",
            "veg",
        ]

        for phrase in removable_phrases:
            text = text.replace(phrase, " ")

        return " ".join(text.split()).strip()

    def has_matching_dishes(self, restaurant_id, diet):
        restaurant_dishes = self.dishes_by_restaurant.get(
            restaurant_id, []
        )

        if not restaurant_dishes:
            return False

        veg_count = 0
        nonveg_count = 0
        egg_count = 0

        for dish in restaurant_dishes:
            veg_type = self.normalize(dish.get("veg_type"))

            if veg_type == "veg":
                veg_count += 1
            elif veg_type == "nonveg":
                nonveg_count += 1
            elif veg_type in ("egg", "eggetarian"):
                egg_count += 1

        if diet == "veg":
            return veg_count > 0

        if diet == "pure_veg":
            return (
                veg_count > 0
                and nonveg_count == 0
                and egg_count == 0
            )

        if diet == "nonveg":
            return nonveg_count > 0

        if diet == "eggetarian":
            return veg_count > 0 or egg_count > 0

        return True

    def search_restaurants(
        self,
        city=None,
        cuisine=None,
        min_rating=None,
        open_only=True,
        query=None
    ):
        print("\n--- COMMERCE RESTAURANT SEARCH ---")
        print("CITY:", city)
        print("CUISINE:", cuisine)
        print("QUERY:", query)
        print("MIN RATING:", min_rating)
        print("OPEN ONLY:", open_only)

        results = list(self.restaurants)

        print("INITIAL RESTAURANT COUNT:", len(results))

        diet = self.extract_diet_filter(cuisine, query)
        print("DETECTED DIET FILTER:", diet)

        actual_cuisine = cuisine

        if cuisine and diet:
            normalized_cuisine = self.normalize(cuisine)

            dietary_cuisine_values = {
                "veg", "vegetarian", "pure veg",
                "pure vegetarian", "nonveg", "non veg",
                "non-vegetarian", "non vegetarian",
                "eggetarian"
            }

            if normalized_cuisine in dietary_cuisine_values:
                actual_cuisine = None

        if city:
            requested_city = self.normalize_city(city)

            results = [
                restaurant for restaurant in results
                if self.normalize_city(
                    restaurant.get("city", "")
                ) == requested_city
            ]

            print("AFTER CITY FILTER:", len(results))

        if actual_cuisine:
            requested_cuisine = self.normalize(actual_cuisine)

            results = [
                restaurant for restaurant in results
                if requested_cuisine in self.normalize(
                    restaurant.get("cuisine", "")
                )
            ]

            print("AFTER CUISINE FILTER:", len(results))

        if diet:
            results = [
                restaurant for restaurant in results
                if self.has_matching_dishes(
                    restaurant.get("id"), diet
                )
            ]

            print("AFTER DIET FILTER:", len(results))

        search_term = self.clean_search_text(query, diet)

        if search_term:
            searchable_fields = (
                "name",
                "cuisine",
                "description",
                "category",
                "food_type",
                "tags",
            )

            filtered_results = []

            for restaurant in results:
                searchable_text = " ".join(
                    self.normalize(restaurant.get(field, ""))
                    for field in searchable_fields
                )

                if search_term in searchable_text:
                    filtered_results.append(restaurant)

            results = filtered_results
            print("AFTER QUERY FILTER:", len(results))

        if min_rating is not None:
            results = [
                restaurant for restaurant in results
                if float(restaurant.get("rating", 0) or 0)
                >= float(min_rating)
            ]

            print("AFTER RATING FILTER:", len(results))

        if open_only:
            results = [
                restaurant for restaurant in results
                if restaurant.get("is_open", True) is True
            ]

            print("AFTER OPEN FILTER:", len(results))

        print("FINAL RESTAURANT COUNT:", len(results))

        return results

    def resolve_restaurant(self, restaurant_name, city=None):
        """
        Resolve a restaurant name to its backend restaurant record.
        Exact name matches are preferred over partial matches.
        """

        search_name = self.normalize(restaurant_name)

        if not search_name:
            return None

        candidates = self.restaurants

        if city:
            requested_city = self.normalize_city(city)

            candidates = [
                restaurant for restaurant in candidates
                if self.normalize_city(
                    restaurant.get("city", "")
                ) == requested_city
            ]

        exact_matches = [
            restaurant for restaurant in candidates
            if self.normalize(restaurant.get("name")) == search_name
        ]

        if len(exact_matches) == 1:
            return exact_matches[0]

        if len(exact_matches) > 1:
            return None

        partial_matches = [
            restaurant for restaurant in candidates
            if (
                search_name in self.normalize(restaurant.get("name", ""))
                or self.normalize(restaurant.get("name", "")) in search_name
            )
        ]

        if len(partial_matches) == 1:
            return partial_matches[0]

        # Ambiguous matches must not select an arbitrary restaurant.
        return None

    def get_menu(self, restaurant_id, profile=None):
        restaurant = self.get_restaurant(restaurant_id)

        if restaurant is None:
            raise ValueError("Restaurant not found")

        menu = self.dishes_by_restaurant.get(
            restaurant_id, []
        )

        if profile is None:
            return menu

        diet = self.normalize(
            getattr(profile, "diet", "")
        )

        allergens = {
            self.normalize(allergen)
            for allergen in getattr(profile, "allergens", [])
        }

        filtered_menu = []

        for dish in menu:
            veg_type = self.normalize(dish.get("veg_type", ""))

            if diet in ("veg", "vegetarian") and veg_type != "veg":
                continue

            if diet == "jain":
                if veg_type != "veg":
                    continue
                if not dish.get("jain_friendly", False):
                    continue

            if diet == "eggetarian" and veg_type == "nonveg":
                continue

            dish_allergens = {
                self.normalize(allergen)
                for allergen in dish.get("allergens", [])
            }

            if allergens.intersection(dish_allergens):
                continue

            filtered_menu.append(dish)

        return filtered_menu

    def get_restaurant(self, restaurant_id):
        return next(
            (
                restaurant
                for restaurant in self.restaurants
                if restaurant.get("id") == restaurant_id
            ),
            None
        )

    def get_dish(self, dish_id):
        return next(
            (
                dish
                for dish in self.dishes
                if dish.get("id") == dish_id
            ),
            None
        )


# Shared service instance
commerce = CommerceService()
