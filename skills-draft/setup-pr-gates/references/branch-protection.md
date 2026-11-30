# Branch protection and the preflight

Detailed payload and preflight for Step 2 of the parent skill. The short version in
SKILL.md carries the two rules that cannot be skipped: `required_conversation_resolution`
is a top-level field of the protection object, and at least one required check must be the
review check — protection that names only lint and tests leaves "a review happened"
unenforced.


This is the port of "a PR can't merge while any finding is open". Set it on the default
branch:

```bash
gh api "repos/{owner}/{repo}/branches/{branch}/protection" -X PUT --input - <<'JSON'
{
  "required_status_checks": {
    "strict": true,
    "contexts": ["<check name from step 1>", "<second check>"]
  },
  "enforce_admins": false,
  "required_pull_request_reviews": {
    "dismiss_stale_reviews": true,
    "require_code_owner_reviews": false,
    "require_last_push_approval": false,
    "required_approving_review_count": 0
  },
  "required_conversation_resolution": true,
  "restrictions": null
}
JSON
```

`required_conversation_resolution: true` is the field that makes "every finding has to be
answered" mechanical instead of a request. It is a **top-level** field of the protection
object, not a member of `required_pull_request_reviews` — put it there and the PUT is
rejected. `required_approving_review_count: 0` keeps the change reversible — raise it when
the repo has real reviewers. `enforce_admins: false` keeps the owner's own escape hatch; set
it to `true` once the team trusts the gate.

Build the payload with the script rather than by hand, so the field names cannot drift:

```bash
python3 scripts/build_protection.py --checks "<check name from step 1>,<second check>" \
  --branch main --conversation-resolution true
```

It refuses (exit 2) to print a payload with no checks, and it prints exactly the object to
pipe into the PUT above.

At least one required check must be the review check from step 3. Protection that names only
lint and tests leaves "a review happened" unenforced: the PR merges with nothing reviewed and
no check goes red. If the repo has no review workflow yet, install one first — never point
protection at a check that does not exist.

If the repo already has protection, read it first and merge your change in — never clobber
settings you did not set:

```bash
gh api "repos/{owner}/{repo}/branches/{branch}/protection"
```

### Before you write: the preflight

Writing branch protection changes what every future push in that repo can do. Run the
preflight first and let it refuse:

```bash
python3 scripts/gate_preflight.py <<'JSON'
{
  "owner": "<owner>",
  "repo": "<repo>",
  "remote_url": "<git remote get-url origin>",
  "authenticated_login": "<gh api user --jq .login>",
  "default_branch": "main",
  "has_ci": "true",
  "detected_checks": "<names from step 1>",
  "protection_exists": "false",
  "is_fork": "false",
  "target_is_protected_branch_of_other_repo": "false",
  "read_only_host": "false"
}
JSON
```

Exit 0 means ALLOW; exit 4 means REFUSE, with one reason per line. It refuses when the
remote is not owned by the authenticated user, when the repo has no CI yet, when no check
names were detected, when the repo is a fork, when the host is read-only, when the target
branch belongs to another repo, and when protection already exists (changing an existing
gate needs explicit approval — pass `"force": "true"` only after the user says so).

