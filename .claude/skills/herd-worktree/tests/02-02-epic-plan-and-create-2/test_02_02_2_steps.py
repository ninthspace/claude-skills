"""Story 02-02 S2: the order of `create`'s steps.

Criterion:
- `create` runs a list of named steps in this order, later stories registering
  theirs at their place: `check` (every blocking conflict `plan` reports),
  `clone`, `branch`, `copy_files`, `rewrite_config`, `keep_clean`, `solo`,
  `sqlite`, `mysql`, `herd_link`, `herd_secure`, `herd_isolate`, `composer`,
  `storage_link`, `npm_install`, `npm_build`; the order is asserted from
  `create.STEPS` `[unit]`

Interface fixed here: `create.STEPS` is a list of `(name, function)` pairs
(see create_fixture_02_02_2 for how the pipeline reads it).
"""

import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

from create_fixture_02_02_2 import STEP_NAMES, create_module, step_names  # noqa: E402


def test_steps_are_named_in_the_stated_order():
    create = create_module()
    assert step_names(create) == STEP_NAMES


def test_each_step_is_a_name_with_a_callable():
    create = create_module()
    for entry in create.STEPS:
        name, function = entry
        assert isinstance(name, str)
        assert callable(function), f"step {name} has no callable"

