# Project instructions

## Git hosting

- The user requires all project branches and commits to be pushed to GitHub only.
- GitHub remote: `spoc`, repository `https://github.com/sathyaprakash-del/spoc.git`.
- Keep the existing Bitbucket `origin` remote configured, as the user requested, but never push commits, branches or tags to it or to another Bitbucket URL.
- The unwanted Bitbucket `media-plan-audit` branch was deleted; do not recreate it there.
- Use `git push spoc <branch>` explicitly. Local `remote.pushDefault` and this review branch's push remote should point to `spoc`.
- Prefer simple descriptive branch names without a `codex/` prefix, as requested by the user.
