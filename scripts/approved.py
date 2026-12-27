"""Final publication interlock; bind review to this run and verification."""

import os

from factory import clean, fetch, field, require
from review import validate

sha = field("verified")
clean(sha)
approval = fetch(field("approval"))
receipt = fetch(approval["receipt"])
require(receipt["manifest"] == field("manifest"), "Wrong integration manifest")
require(
    receipt["base"] == field("base")
    and receipt["commit"] == sha
    and receipt["run"] == os.environ["PLAYBOOK_RUN_ID"]
    and receipt["packet"] == "none",
    "Not the verified delivery",
)
require(validate(approval["review"], sha) == "pass", "Not approved")
