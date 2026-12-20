# Dataset column mapping

Source: [ManikaSaini/zomato-restaurant-recommendation](https://huggingface.co/datasets/ManikaSaini/zomato-restaurant-recommendation)  
File: `zomato.csv` (~51.7k rows, Bangalore Zomato listings)

## Source → canonical schema

| Source column | Canonical field | Notes |
| --- | --- | --- |
| `name` | `name` | Rows with blank name are dropped |
| `location` | `location` | Neighborhood / area (e.g. Banashankari); trimmed |
| `listed_in(city)` | `extra.listed_in_city` | Listing city bucket (also Bangalore areas) |
| (derived) | `extra.city` | `"Bangalore"` for this dataset (addresses are Bangalore) |
| `address` | `address` | Full address string |
| `cuisines` | `cuisine` | Split on `,`; trimmed tokens |
| `approx_cost(for two people)` | `cost_for_two` | Strip commas/currency; unparseable → null |
| (derived) | `budget_band` | From cost percentiles or `BUDGET_*` env overrides |
| `rate` | `rating` | Parse `4.1/5` → `4.1`; `NEW`/`-`/blank → null |
| `votes` | `votes` | Strip commas; coerce int |
| `url` (normalized) | `id` | SHA1 of name+address+location (stable); `url` kept in `extra` |
| `rest_type` | `extra.rest_type` | Optional display/context |
| `online_order`, `book_table`, `phone`, `dish_liked`, `reviews_list`, `menu_item`, `listed_in(type)` | — | Not loaded into processed store (size / MVP scope) |

## Location matching (filters)

User `location` preference is matched case-insensitively if it appears in (or equals) any of:

- neighborhood `location`
- `address`
- `extra.city` / `extra.listed_in_city`

So `"Bangalore"` matches the full dataset; `"Banashankari"` matches that area; `"Delhi"` yields no candidates for this source file.

`GET /api/meta/cities` returns the union of those searchable labels (neighborhoods + city + listed-in city) for free-text autocomplete — not a forced dropdown.
