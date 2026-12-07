# Writing Integration Tests

Start at [`tests/TESTING.md`](../TESTING.md) to decide whether a test is unit or
integration. This guide covers `tests/integration/` only.

The integration suite runs **in parallel** with pytest-xdist (`-n 4` in CI, `--dist loadgroup`
via `addopts` in `pyproject.toml`). Every rule in this document exists to keep tests correct
and flake-free under that model. New tests must follow these patterns; a test that passes
sequentially but races other workers will fail intermittently in CI and is considered broken.

## Which tests run on a PR

A PR runs only the integration tests its change can affect. Pushes to `main`/`next`, manual
runs, release PRs, and PRs labeled `ci:full-integration` run the whole suite.

A test is selected when any of these holds:

- Its own test file changed.
- A source module it depends on changed. A test depends on every collection it reaches
  through `client.<attr>` (or `async_client.<attr>`), either in the test file or in any
  fixture it uses, plus everything those collection modules import, including resources.
- It cannot be attributed to any source module. Such a test always runs.

Changes to `src/albert/core/`, `src/albert/collections/base.py`, `src/albert/client.py`,
`src/albert/exceptions.py`, `tests/integration/conftest.py`, `tests/integration/seeding.py`,
`tests/integration/utils/`, `tests/utils/`, `pyproject.toml`, or the test workflow select
everything. The full list lives in `FULL_RUN_TRIGGERS` in `tests/utils/affected.py`.

Nothing is maintained by hand: the attribute-to-collection map is read from
`src/albert/client.py`, so a new collection is picked up automatically. Reach collections
through `client.<attr>` as the existing tests do; a test that gets a collection some other
way may be under-selected.

Preview the selection locally:

```bash
git diff --name-only origin/main...HEAD > /tmp/changed.txt
uv run python -m pytest tests/integration -p tests.utils.affected \
    --changed-files /tmp/changed.txt --collect-only -q
```

## How the parallel model works

- Each xdist worker is a separate process with its **own copy of every session-scoped fixture**.
- `seed_prefix` is a per-worker `SDK-Test-<uuid>` string. All seeded entity names include it,
  so workers never collide on names.
- `--dist loadgroup` assigns tests to workers by their `xdist_group` mark. All tests in one
  group run on one worker, so they share one set of session fixtures.
- Tests **without** a group mark are scheduled one by one onto any free worker. Two tests from
  the same unmarked file can land on different workers, and each worker will build its own copy
  of every session fixture those tests request.
- Workers finish at different times. When a worker finishes, its session fixture teardowns
  **delete its seeded entities while other workers are still running tests**.

That last point drives most of the rules below.

## Rule 1: assign the right xdist group

Any test file that uses a session-scoped `seeded_*` or expensive `static_*` fixture must carry
a module-level mark:

```python
pytestmark = pytest.mark.xdist_group("datatemplates")
```

Pick the group whose worker already builds the fixtures you need:

| Group | Owns fixture chain | Files (non-exhaustive) |
|---|---|---|
| `tasks` | `seeded_tasks` and everything under it (`seeded_workflows`, `seeded_notes`, `seeded_links`, `seeded_reports`). Also pulls `seeded_products` (one formulation) for the batch-task seed. Do not add tests here unless they need `seeded_tasks`. | test_tasks, test_batch_data, test_property_data, test_notes, test_links, test_reports, test_workflows, resources/test_sheets_task_rows |
| `sheets` | `seeded_worksheet`, `seeded_sheet`, `seeded_products` (one formulation) | test_worksheet, test_product_design, resources/test_sheets, test_sds |
| `sheetcolumns` | `seeded_worksheet`, `seeded_sheet` (own worker copy). Column-mutation tests split from `resources/test_sheets` so the two groups run on different workers. | resources/test_sheets_columns |
| `sheetcalculations`, `sheetcalculationedits` | Each builds its own private sheet with `private_sheet` (`seeding.py`); no `seeded_*` fixtures. Split so reading and editing calculations run on different workers. | resources/test_sheets_calculations, resources/test_sheets_calculation_edits |
| `inventory` | `seeded_inventory`, `seeded_lots`, `seeded_pricings`, `seeded_label_templates`. `test_attributes` stays here because value tests bind to inventory/lots. | test_inventory, test_attachments, test_lots, test_pricings, test_label_templates, test_attributes |
| `datatemplates` | `seeded_data_templates`, `seeded_data_columns`, `seeded_units`, `seeded_parameters`, `seeded_parameter_groups`, `seeded_targets`, `seeded_smart_dataset` | test_data_templates, test_data_columns, test_units, test_parameters, test_parameter_groups, test_targets, test_smart_datasets, test_design_runs |
| `projects` | `seeded_projects`, `seeded_locations`, `seeded_storage_locations`, `seeded_cas`, `seeded_companies`, `seeded_notebooks`. Also `static_custom_fields` (used by `test_substance_v4`). | test_projects, test_notebooks, test_locations, test_storage_locations, test_company, test_substance_v4 |
| `bt` | `seeded_btdataset`, `seeded_btmodelsession`, `seeded_btmodel`, `seeded_btinsight` | test_btdataset, test_btmodel, test_btinsight |
| `entitytypes`, `teams`, `tags`, `customtemplates`, `lists`, `customfields` | one small fixture family each | the matching single file |

Guidelines:

- **New test file for an existing collection**: use the group that already owns its fixtures.
- **New fixture family with no dependency on existing chains**: create a new group named after
  the module (like `teams` or `bt`). One group per independent family.
- **File uses only `client` / function-scoped fixtures**: leave it unmarked so
  the scheduler can balance it freely. The moment it grows a `seeded_*` dependency, add a mark.
- Never split one file across groups; `pytestmark` applies to the whole module. If two tests in
  one file genuinely need different heavy chains, that is a sign they belong in different files.
- Group assignment affects wall time. `sheets` and `sheetcolumns` are the critical path
  (every `add_formulation` costs tens of seconds), followed by `tasks`. Do not add slow tests
  to these groups if another group's fixtures suffice; a test that builds its own sheet
  (like `resources/test_sheets_task_rows`) belongs with the group that owns its other seeds.
- The heaviest groups are listed in `_HEAVY_XDIST_GROUPS` in `conftest.py` and are scheduled
  first (`--no-loadscope-reorder` keeps that order). Add a group there only after CI
  `--durations` show it on the critical path.
- Before adding a test, check that no existing test already calls the same method with the
  same assertions. Extend the existing test instead of adding a near-duplicate, and keep
  client-side validation checks (no server call) in `tests/unit/`.

## Rule 2: treat shared seeded fixtures as read-only

Session fixtures (`seeded_tags`, `seeded_locations`, ...) are shared by every test on the
worker, and their list order matters (seeding helpers index into them).

- Never delete, rename, or update an entity owned by a `seeded_*` fixture.
- A test that exercises update/delete creates its **own private entity** and cleans it up in
  `try/finally`, suppressing `NotFoundError`:

```python
def test_tag_update(client: Albert):
    test_tag = client.tags.create(tag=Tag(tag=f"TEST - rename me {uuid.uuid4()}"))
    try:
        ...asserts...
    finally:
        with suppress(NotFoundError):
            client.tags.delete(id=test_tag.id)
```

- Name private entities with `seed_prefix` or `TEST - <uuid>` so leaked entities are
  identifiable and never collide across workers.

## Rule 3: never assert on unscoped search results

`text=` and `name=` search parameters are **tokenized full-text queries**, not prefix or
substring filters. `text=seed_prefix` still matches unrelated old records (tokens like "SDK"
and "Test"), including entities the client cannot read (ACL 403) or that another worker just
deleted. The search index also lags writes by seconds.

For any search-based assertion:

1. Scope the query with `text=`/`name=` set to `seed_prefix` (reduces noise).
2. **Filter results to the ids owned by the fixture** (correctness).
3. Wrap the fetch in `poll_until` from `tests/utils/wait.py` (index lag).

```python
from tests.utils.wait import poll_until


def test_hydrate_project(client: Albert, seed_prefix: str, seeded_projects: list[Project]):
    seeded_ids = {p.id for p in seeded_projects}
    projects = poll_until(
        lambda: [
            p
            for p in client.projects.search(text=seed_prefix, max_items=100)
            if p.id in seeded_ids
        ]
    )
    assert projects, "Expected at least one project in search results"
```

`poll_until` stops at the first **non-empty** result by default. Our NoSQL store plus
search index is eventually consistent, so freshly seeded items become visible one by one
and a partial page is normal during indexing. One rule decides how to poll: **whatever
stops the polling must imply the assertion that follows.** When asserting on a specific
item, filter the fetched page to that item's id, so a non-empty result means the item is
visible. When the assertion needs the **complete** expected set (exact-equality or
exact-count asserts against your fixture's ids), pass a `predicate` so polling continues
until the set is whole; without it the test flakes the moment one item indexes before
the rest:

```python
expected_ids = {f"INV{lot.inventory_id}" for lot in seeded_lots if ...}
results = poll_until(
    lambda: search_scoped(...),
    predicate=lambda results: {f"INV{p.id}" for p in results} == expected_ids,
)
assert {f"INV{p.id}" for p in results} == expected_ids
```

Even with a predicate, a rare timeout is expected behavior of an eventually consistent
index. A timeout usually means indexing lag, so re-run once. A repeat failure means the
predicate or the code under test is wrong; investigate it like any other failure.

Also:

- Never assert **exact counts** of unscoped `search()`/`get_all()` results; other workers
  create and delete entities concurrently. Count only your own fixture's ids, or better, skip
  the search round-trip and use the fixture directly (see `test_get_by_ids`).
- Hydrating or `get_by_id`-ing an entity you did not seed can 403/404 at any moment.
- Watch id formats: inventory search items drop the `INV` prefix, so compare with
  `f"INV{item.id}"`.

## Rule 4: seeding conventions (`tests/integration/conftest.py` / `seeding.py`)

- Seed data generators live in `tests/integration/seeding.py`; every generated name embeds `seed_prefix`.
- Fixtures create entities concurrently through `_pmap` (order-preserving, retries once on
  5xx because urllib3 does not retry POSTs) and tear down through `_delete_all`.
- **Append** new seed entities at the end of a generator's list. Tests and other seeders index
  into these lists (`seeded_locations[2]`), so reordering or removing entries breaks them.
- Shared, non-prefixed static entities (`static_custom_fields`, `static_lists`) go through
  `_get_or_register`, which **GETs first** and creates only if missing. Parallel GETs
  within a worker are fine; same-name creates across workers still 504, which is why
  create is the fallback rather than the default. The `entitytypes` endpoint 500s under
  concurrent creates, so `seeded_entity_types` stays sequential.
- `seeded_products` is a **single** formulation. `add_formulation` is the most expensive
  seed call in the suite; do not add more formulas to that fixture without measuring.
- The fixed `time.sleep(1.5)` / `time.sleep(3)` calls after seeding are deliberate
  search-index buffers. Do not remove them; in tests, prefer `poll_until` over new sleeps.

## Rule 5: general hygiene

- No HTTP fakes or mocks here; a test that fakes the transport belongs in `tests/unit/`.
- Docstrings crisp, start with "Test ...".
- The shared `client` is session-scoped and used from multiple threads during seeding; do not
  add fixture code that mutates client/session state.
- Env vars required: `ALBERT_CLIENT_ID_SDK`, `ALBERT_CLIENT_SECRET_SDK`, `ALBERT_BASE_URL`.

## Running

```bash
uv run pytest tests/integration -n 4                          # parallel, same as CI
uv run pytest tests/integration/collections/test_tags.py -v   # single file, sequential
```

Before opening a PR that touches fixtures or adds tests to a group, run at least the affected
group's files with `-n 4` to catch cross-worker races.

## Checklist for a new test file

- [ ] `pytestmark = pytest.mark.xdist_group("...")` chosen per Rule 1 (or deliberately unmarked because only `client` is used)
- [ ] No mutation of `seeded_*` entities; private entities cleaned up in `try/finally`
- [ ] Search assertions scoped, id-filtered, and wrapped in `poll_until` (with a `predicate` when asserting a complete expected set)
- [ ] No exact-count asserts on global queries
- [ ] Names of created entities include `seed_prefix` or `TEST - <uuid>`
- [ ] Ran the file plus its group with `-n 4` locally
