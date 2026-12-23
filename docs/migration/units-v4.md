# Units v3 → v4 (🧪 Beta)

!!! warning "Beta Feature"
    `units_v4` and `unit_families_v4` are currently in beta. Do not use them in
    production or without explicit guidance from Albert. They currently fall outside the
    Albert support contract. The v3 `client.units` collection continues to work without
    any changes, so adopting the v4 collections is entirely opt-in.

## What's changing

The "v3" and "v4" labels refer to the underlying Albert backend API version, not SDK
version numbers. Today, `client.units` calls the v3 backend API, which stores a flat
list of units with an optional `UnitCategory`. The new `client.units_v4` and
`client.unit_families_v4` collections wrap the v4 backend API, which introduces
**unit families** and **SI-based conversion**: a convertible unit knows its SI unit
and conversion factor, and units that share an SI basis are grouped into a family.

**Timeline:**

| SDK version | What's available |
|---|---|
| 1.x (current) | `client.units` (v3), plus `client.units_v4` and `client.unit_families_v4` (beta) |
| 2.0 (planned) | `units_v4` is planned to become `units`, `unit_families_v4` to become `unit_families`; v3 is planned for removal |

The planned 2.0 migration is expected to require only these renames. Check the 2.0
release notes for the final migration scope.

---

## What's new in v4

- **Unit families** replace the fixed `UnitCategory` enum. A family is a first-class
  record (`UnitFamilyV4`) you can create, search and update.
- **Convertible units** carry an SI mapping (`si_unit`, `si_value`) that Albert resolves
  from a reference unit symbol or a unit expression such as `"1000*g"`.
- **Non-convertible units** (for example `batch`) are linked to families explicitly.
- **Conflict checks** with `lookup()` before creating a unit or family.
- **SI preview** with `get_compatible()` to see what Albert will resolve before creating.
- **Legacy setup** with `setup()` to add a type and, for convertible units, an SI mapping
  to an existing Custom (Legacy) unit.
- **Optimistic locking** on updates is handled for you: `update()` sends the version it
  read, so a concurrent edit raises `PreconditionFailedError` instead of being overwritten.

---

## Side-by-side comparison

| | v3 `client.units` | v4 `client.units_v4` |
|---|---|---|
| Get by ID | `get_by_id(id=...)` | `get_by_id(id=...)` |
| Bulk get | `get_by_ids(ids=[...])` | `get_by_ids(ids=[...])` |
| Get by name | `get_by_name(name=..., exact_match=...)` | No direct full-record equivalent; use `lookup(name=...)` for existence or `search(text=...)` followed by `get_by_id()` |
| Get or create | `get_or_create(unit=...)` | No direct equivalent; look up the name, then create explicitly |
| List / search | `get_all(name=..., category=...)` | `search(text=..., type=..., family_name=...)` |
| Create | `create(unit=Unit(...))` | `create(unit=UnitV4(...))` |
| Update | `update(unit=...)` | `update(unit=...)`, using an update-ready object described below |
| Delete | `delete(id=...)` | `delete(id=...)` |
| Exists check | `exists(name=...)` | `lookup(symbol=...)` or `lookup(name=...)` |
| Grouping | `UnitCategory` enum | Unit families (`client.unit_families_v4`) |
| SI conversion | ❌ | ✅ `si_unit`, `si_value`, `get_compatible()` |
| Legacy setup | ❌ | `setup(unit=..., unit_family_id=...)` |
| Return model | `Unit` | `UnitV4` |

---

## Migrating

Initialize the client once, then reuse it in the examples below:

```python
from albert import Albert

client = Albert()
```

### `get_by_id` / `get_by_ids`

```python
# v3
unit = client.units.get_by_id(id="UNI123")

# v4 accepts UUID and UNI... IDs
unit = client.units_v4.get_by_id(id="UNI123")
units = client.units_v4.get_by_ids(ids=["UNI123", "UNI456"])
```

UUIDs are accepted unchanged. Bare non-UUID IDs are uppercased and prefixed with `UNI`
or `UNF` as appropriate. For prefixed UUIDs, only the prefix is normalized, so the UUID
suffix keeps its case. This differs from some legacy `UnitId` edge cases.

### `get_all` → `search`

```python
from albert.resources.units import UnitCategory
from albert.resources.units_v4 import UnitV4Type

# v3
for unit in client.units.get_all(category=UnitCategory.MASS, max_items=50):
    print(unit.name, unit.symbol)

# v4: filter by family name and type instead of category
for unit in client.units_v4.search(
    family_name=["Mass"], type=[UnitV4Type.CONVERTIBLE], max_items=50
):
    print(unit.name, unit.symbol, unit.si_unit)
```

Filter migration details:

| v3 `get_all()` | v4 equivalent | Notes |
|---|---|---|
| `name` | `text` or `lookup(name=...)` | `text` is free-text search. `lookup()` checks names without case sensitivity and returns references rather than full records. |
| `category` | `family_name` | Filter by family name instead of `UnitCategory`. |
| `exact_match` | `lookup(name=...)` | Use this for an existence check rather than a full record. |
| `verified` | No direct equivalent | `origin` describes who manages the unit; it is not a boolean verification mapping. |
| `start_key` | No caller-facing equivalent | v4 manages continuation internally. |
| `order_by` | `order_by` | v3 defaults to descending. v4 uses the platform's default ordering unless you set a direction. |
| `max_items` | `max_items` | Both default to all matching results. |

V4 also supports `status`, `origin`, `type`, `family_name`, `created_by`, and `sort_by`.
`created_by` accepts creator display names, not user IDs.

### `create`

```python
from albert.resources.units import Unit, UnitCategory
from albert.resources.units_v4 import UnitFamilyV4Ref, UnitV4, UnitV4Type

# v3
unit = client.units.create(unit=Unit(name="Grams", symbol="g", category=UnitCategory.MASS))

# v4, convertible: Albert resolves SI unit, SI value and families from ref_unit
unit = client.units_v4.create(
    unit=UnitV4(name="Grams", symbol="g", type=UnitV4Type.CONVERTIBLE, ref_unit="g")
)

# v4, non-convertible: link families by ID
unit = client.units_v4.create(
    unit=UnitV4(
        name="Batch",
        symbol="batch",
        type=UnitV4Type.NON_CONVERTIBLE,
        unit_families=[UnitFamilyV4Ref(id="UNF3")],
    )
)
```

Create requirements:

| Record | Required fields |
|---|---|
| Convertible unit | `name`, non-empty `symbol`, `type=UnitV4Type.CONVERTIBLE`, and `ref_unit` or `ref_unit_exp` |
| Non-convertible unit | `name`, non-empty `symbol`, and `type=UnitV4Type.NON_CONVERTIBLE`; `unit_families` supplies optional family links |
| Convertible family | `name`, `type=UnitFamilyV4Type.CONVERTIBLE`, and `ref_unit` or `unit_expression` |
| Non-convertible family | `name` and `type=UnitFamilyV4Type.NON_CONVERTIBLE` |

### `update`

The get-modify-update pattern is similar, but v4 requires an update-ready object returned
by `get_by_id()`, by a prior v4 `update()`, or, for units, by `setup()`. Results from
`create()`, `get_by_ids()`, and `search()` are not update-ready; read them with
`get_by_id()` first. Only changed, updatable fields are sent.

```python
unit = client.units_v4.get_by_id(id="UNI123")
unit.synonyms = ["g", "gram", "grams"]
unit = client.units_v4.update(unit=unit)
```

!!! note "Type and SI mapping are fixed after setup"
    `type`, `si_unit`, `si_value`, `ref_unit`, `ref_unit_exp` and `ref_unit_value` cannot
    be changed after a unit is set up, because changing the mapping would alter historical
    measurements. Create a new unit instead.

V3 updates `category`, `symbol`, and `synonyms`. V4 units update `name`, `description`,
`symbol`, and `synonyms`; non-convertible units can also update `unit_families`. There is
no v4 `category` update. Use `unit_families=[]` to clear a non-convertible unit's family
links; `unit_families=None` is not a supported way to clear family links. V4 families
update only `name` and `description`. An update with no changed updatable fields returns
the input object without changing it.

### Set up a Custom (Legacy) unit

Existing v3 units can appear in v4 with the `Custom (Legacy)` origin and no `type`. Fetch
the unit, choose its type and mapping, then call `setup()`. Do not pass it to `update()`
until setup is complete. Supply a non-empty `symbol` if the legacy record lacks one.

```python
from albert.resources.units_v4 import UnitV4Type

legacy = client.units_v4.get_by_id(id="UNI123")
if not legacy.symbol or not legacy.symbol.strip():
    legacy.symbol = "g"
legacy.type = UnitV4Type.CONVERTIBLE
legacy.ref_unit = "g"
legacy = client.units_v4.setup(unit=legacy, unit_family_id="UNF1")

# The returned record supports a subsequent update.
legacy.description = "Grams used for powders"
legacy = client.units_v4.update(unit=legacy)
```

For a non-convertible unit, set `type=UnitV4Type.NON_CONVERTIBLE` and provide
`unit_families`. The family identified by `unit_family_id` must be included. For a
convertible unit, Albert resolves the families from `ref_unit` or `ref_unit_exp`, and
`unit_family_id` must identify one of the resolved families. Setup is allowed only once.
To clear an existing `description` or `synonyms`, complete setup and then call `update()`.
Updates to existing references continue in the background after setup returns; the returned
unit does not indicate that those reference updates have completed.

### `exists` → `lookup`

```python
# v3
if client.units.exists(name="Grams"):
    ...

# v4: check by symbol or name, and see near-duplicates
result = client.units_v4.lookup(symbol="g")
if result.exists:
    ...
for similar in result.similar_matches:
    print(similar.symbol, similar.name)
```

Provide exactly one of `symbol` or `name`. Symbol existence checks are case-sensitive;
name existence checks ignore case. `similar_matches` also ignores case.

### Unit families (new in v4)

```python
from albert.resources.unit_families_v4 import UnitFamilyV4, UnitFamilyV4Type

family = client.unit_families_v4.create(
    unit_family=UnitFamilyV4(
        name="Force", type=UnitFamilyV4Type.CONVERTIBLE, unit_expression="kg*m/s^2"
    )
)
print(family.si_unit, family.dimension)

for family in client.unit_families_v4.search(dimension=["Mass"]):
    print(family.name, family.si_unit)
```

Families also support `get_by_id()`, `get_by_ids()`, `update()`, `lookup(name=...)`, and
`delete()`. Family name lookup ignores case, and `similar_matches` is currently empty.
Family updates require an object returned by `get_by_id()` or a prior `update()` and can
change only `name` and `description`.

Unit and family deletion deactivates the record. The name, and for a unit the symbol,
become available for reuse.

### Errors

- `ValueError` reports missing IDs, missing or blank unit symbols, invalid lookup or
  compatibility selectors, objects that are not update-ready, changed IDs, repeat setup,
  immutable type or SI changes, and unsupported family changes.
- `PreconditionFailedError` reports that another writer changed the record after you read
  it. Fetch it again with `get_by_id()` and reapply your changes.

---

## Models reference

All v4 models live in `albert.resources.units_v4` and
`albert.resources.unit_families_v4`. The planned SDK 2.0 migration is expected to drop
the `V4` infix; confirm the final names in the 2.0 release notes.

| Model | Used by | Purpose |
|---|---|---|
| `UnitV4` | `create`, `get_by_id`, `get_by_ids`, `search`, `setup`, `update` | Unit record for full and search results; SI mapping and family references are present when available |
| `UnitV4Type` | `UnitV4`, `search` | `Convertible` or `Non-Convertible` |
| `UnitV4Origin` | `UnitV4`, `search` | `Albert Managed`, `Custom`, or `Custom (Legacy)` |
| `UnitFamilyV4Ref` | `UnitV4`, `UnitV4Compatible`, `UnitFamilyV4.same_si_basis_families`, `UnitFamilyV4Lookup.similar_matches` | `{id, name}` reference to a family |
| `UnitV4Ref` | `UnitV4Lookup` | `{id, name, symbol}` reference to a unit |
| `UnitV4Lookup` | `lookup` | `exists` flag plus `similar_matches` |
| `UnitV4Compatible` | `get_compatible` | Resolved SI mapping, dimension and compatible families |
| `UnitFamilyV4` | `unit_families_v4.create`, `get_by_id`, `update` | Full unit family record, including linked unit symbols |
| `UnitFamilyV4SearchItem` | `unit_families_v4.search`, `get_by_ids` | Family search result, including linked units and same-SI family names in their lighter search shape |
| `UnitFamilyV4SearchUnit` | `UnitFamilyV4SearchItem` | Linked unit with a required `symbol` and optional `id` and `name` |
| `UnitFamilyV4Type`, `UnitFamilyV4Origin` | `UnitFamilyV4`, `search` | Family type and origin enums |
| `UnitFamilyV4Lookup` | `unit_families_v4.lookup` | `exists` flag plus `similar_matches` |

---

## Response model changes

| Field | v3 `Unit` | v4 `UnitV4` |
|---|---|---|
| `id` | ✅ (`UNI...`) | ✅ (UUID or `UNI...`) |
| `name`, `synonyms` | ✅ | ✅ |
| `symbol` | ✅ | Required on create/setup; may be absent on Custom (Legacy) responses |
| `category` | `UnitCategory` | ❌ replaced by `unit_families` |
| `verified` | ✅ | ❌; `origin` describes management provenance, not an equivalent boolean verification flag |
| `description` | ❌ | ✅ |
| `type` | ❌ | ✅ `UnitV4Type` |
| `si_unit`, `si_value` | ❌ | ✅ |
| `ref_unit`, `ref_unit_exp`, `ref_unit_value` | ❌ | ✅ |
| `unit_families` | ❌ | ✅ `list[UnitFamilyV4Ref]` |
| `status`, `created`, `updated` | ✅ | ✅ |
