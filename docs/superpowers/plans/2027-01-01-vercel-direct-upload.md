# Plan 9: The site goes online from any Vercel account

> **For any agent:** work it task by task and tick each step (`- [ ]`) in the same commit as the code (G11.1).

**Goal:** The go-live command puts the site online from a Vercel account that does not own the GitHub repo. The owner wants the service in a business account, and only the owner of a repo can link it to Vercel.

**Architecture:** A Vercel project that go-live makes has no link to GitHub. Go-live reads the web folder of the commit on `main` with `git archive`, sends each file to `POST /v2/files`, and starts the build with `POST /v13/deployments`. A project that is linked keeps working as before.

**Tech Stack:** Python standard library, Vercel's REST API. No new dependency.

## Global Constraints

- G3.3: no key is printed. G3.4: an agent never opens the form. G10.1: test first. G10.4: no merge without the owner.
- The files come from the commit, never from the disk. So no key and no unfinished change can go online.
- A project with our name that go-live did not make is never changed, unless the owner names it in the form.
- The names, paths and fields follow Vercel's published API description (read on 2027-01-01).

## File Structure

| File | Job |
|---|---|
| `worker/cloud.py` | Makes the project without a link, sends the files, remembers the commit |
| `worker/golive.py` | Reads the files from git. The form says which token |
| `worker/tests/fakecloud.py` | Takes files, checks their digest, refuses a build with a missing file |
| `worker/tests/test_cloud.py`, `worker/tests/test_golive.py` | The tests |
| `docs/go-live.md`, `docs/handoff.md` | What changes for the owner |

## Tasks

### Task 1: Send the site's files

- [x] Failing tests: the project is made without a link and found again, a strange project with our name is left alone, the files of the commit are sent, a lost upload is sent again, a whole run with an account that does not own the repo, the files come from the commit (with the real git)
- [x] `Vercel.project`, `_create`, `_made_here`, `_upload`, `deploy`, `live_commit` and `GoLive.site_files`
- [x] Run the worker tests, and build the site from exactly the files that are sent
- [x] The guide and the handoff
- [x] Commit

## After the tasks

- The owner merges the pull request and runs go-live. It was never run against the real Vercel.
- A merge to `main` does not change the site of an account without a link. Run go-live again for each new version, with a new token.
- The old site in the `ihmorol` account (`humanizer-chi-plum.vercel.app`) has no keys and takes no orders. Its owner can delete it.
