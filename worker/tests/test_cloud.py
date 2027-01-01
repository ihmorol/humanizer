import hashlib
import json

import pytest

from worker import ROOT
from worker.cloud import Anthropic, CloudError, Management, OwnerNeeded, Vercel, google_client
from worker.tests.fakecloud import CALLBACK, CLIENT, REF, REPO, FakeCloud

MIGRATIONS = ROOT / "web" / "supabase" / "migrations"
VERSIONS = [p.name[:14] for p in sorted(MIGRATIONS.glob("*.sql"))]
FILES = {"web/package.json": b"{}\n", "web/app/icon.png": b"\x89PNG\r\n\x00"}
ENV = {"NEXT_PUBLIC_SUPABASE_URL": f"https://{REF}.supabase.co", "SUPABASE_SECRET_KEY": "sb_secret_x"}


@pytest.fixture
def cloud():
    with FakeCloud() as fake:
        yield fake


@pytest.fixture
def supabase(cloud):
    return Management("sbp_token", cloud.url, pause=0)


@pytest.fixture
def vercel(cloud):
    return Vercel("vcp_token", cloud.url, pause=0)


# --- Supabase ---

def test_the_only_project_is_taken(cloud, supabase):
    assert supabase.project()["ref"] == REF


def test_several_projects_need_a_choice(cloud, supabase):
    cloud.projects.append({"ref": "zzzzzzzzzzzzzzzzzzzz", "name": "blog", "status": "ACTIVE_HEALTHY"})
    with pytest.raises(OwnerNeeded, match=f"(?s)supabase_project.*{REF}.*humanizer.*blog"):
        supabase.project()
    assert supabase.project(REF)["name"] == "humanizer"
    with pytest.raises(OwnerNeeded, match="no project"):
        supabase.project("aaaaaaaaaaaaaaaaaaaa")


def test_a_paused_project_is_started_again(cloud, supabase):
    """Supabase pauses a free project after a week without use."""
    cloud.projects[0]["status"] = "INACTIVE"
    with pytest.raises(OwnerNeeded, match="was paused.*few minutes"):
        supabase.project()
    assert ("POST", f"/v1/projects/{REF}/restore", {}, None) in cloud.calls
    cloud.projects[0]["status"] = "COMING_UP"
    with pytest.raises(OwnerNeeded, match="few minutes"):
        supabase.project()


def test_no_project_says_where_to_make_one(cloud, supabase):
    cloud.projects.clear()
    with pytest.raises(OwnerNeeded, match="supabase.com/dashboard/new"):
        supabase.project()


def test_the_site_and_the_worker_get_their_own_secret_key(cloud, supabase):
    public, web, worker = supabase.keys(REF, "humanizer_web", "humanizer_worker")
    assert public == "sb_publishable_" + "p" * 24
    assert web != worker and all(k.startswith("sb_secret_") for k in (web, worker))
    made = cloud.made("POST", "/api-keys")
    assert [(k["type"], k["name"]) for k in made] == [("secret", "humanizer_web"), ("secret", "humanizer_worker")]
    # The second time they are found again.
    assert supabase.keys(REF, "humanizer_web", "humanizer_worker") == [public, web, worker]
    assert len(cloud.made("POST", "/api-keys")) == 2


def test_the_secret_keys_that_the_service_does_not_use_are_known(cloud, supabase):
    cloud.keys.append({"name": "default", "type": "secret", "api_key": "sb_secret_default_" + "s" * 24})
    supabase.keys(REF, "humanizer_web", "humanizer_worker")
    assert supabase.unused == ["default"]


def test_a_key_that_is_not_shown_whole_is_not_used(cloud, supabase):
    cloud.keys.append({"name": "humanizer_web", "type": "secret", "api_key": "sb_secret_abc····"})
    with pytest.raises(CloudError, match="humanizer_web.*Delete it"):
        supabase.keys(REF, "humanizer_web")


def test_a_new_database_gets_every_migration_in_order(cloud, supabase):
    assert supabase.migrate(REF, MIGRATIONS) == VERSIONS
    ran = [s for s in cloud.sql if s.lstrip().startswith("begin;")]
    assert len(ran) == len(VERSIONS)
    for sql, path in zip(ran, sorted(MIGRATIONS.glob("*.sql"))):
        assert path.read_text(encoding="utf-8") in sql and sql.rstrip().endswith("commit;")
    assert supabase.migrate(REF, MIGRATIONS) == []


def test_an_old_database_gets_only_what_it_misses(cloud, supabase):
    """The first files were run by hand in the SQL editor, so nothing recorded them."""
    cloud.versions = set(VERSIONS[:2])
    assert supabase.migrate(REF, MIGRATIONS) == VERSIONS[2:]
    assert cloud.recorded == set(VERSIONS)  # from now on there is a record of all


def test_a_failed_migration_stops_the_next_ones_and_hides_keys(cloud, supabase):
    cloud.break_at = VERSIONS[1]
    with pytest.raises(CloudError) as err:
        supabase.migrate(REF, MIGRATIONS)
    assert VERSIONS[1] in str(err.value) and "already exists" in str(err.value)
    assert cloud.versions == {VERSIONS[0]}


def test_a_migration_that_left_no_trace_is_an_error(cloud, supabase, monkeypatch):
    """The answer was fine, but the database does not have it."""
    real = cloud.query
    monkeypatch.setattr(cloud, "query", lambda body: (201, []) if body["query"].lstrip().startswith("begin;") else real(body))
    with pytest.raises(CloudError, match=VERSIONS[0]):
        supabase.migrate(REF, MIGRATIONS)


def test_google_becomes_the_only_way_in(cloud, supabase):
    cloud.auth["uri_allow_list"] = "https://mine.example/**"
    supabase.sign_in(REF, "https://humanizer.vercel.app", "id.apps.googleusercontent.com", "GOCSPX-x")
    assert cloud.auth["external_google_enabled"] is True and cloud.auth["external_google_client_id"] == "id.apps.googleusercontent.com"
    assert cloud.auth["external_email_enabled"] is False and cloud.auth["external_github_enabled"] is False
    assert cloud.auth["site_url"] == "https://humanizer.vercel.app"
    assert cloud.auth["uri_allow_list"] == "https://mine.example/**,https://humanizer.vercel.app/**"
    supabase.sign_in(REF, "https://humanizer.vercel.app", "id.apps.googleusercontent.com", "GOCSPX-x")
    assert cloud.auth["uri_allow_list"].count("humanizer.vercel.app") == 1


# --- Vercel ---

def test_the_project_of_this_repo_is_found(cloud, vercel):
    assert vercel.project(REPO)["id"] == "prj_1"
    assert vercel.project("OWNER/Humanizer")["id"] == "prj_1"
    assert vercel.project(REPO, "blog")["id"] == "prj_2"  # the form wins
    with pytest.raises(OwnerNeeded, match="shop.*humanizer.*blog"):
        vercel.project(REPO, "shop")


def test_two_projects_of_this_repo_need_a_choice(cloud, vercel):
    cloud.vercel.append({**cloud.vercel[0], "id": "prj_3", "name": "humanizer-old"})
    with pytest.raises(OwnerNeeded, match="vercel_project.*humanizer.*humanizer-old"):
        vercel.project(REPO)


def test_without_a_project_one_is_made(cloud, vercel):
    cloud.vercel.clear()
    project = vercel.project(REPO)
    assert project["id"] == "prj_new"
    [body] = cloud.made("POST", "/v11/projects")
    assert body == {"name": "humanizer", "framework": "nextjs", "rootDirectory": "web"}  # no link: only the repo's owner can make one
    assert vercel.project(REPO)["id"] == "prj_new"  # found again before its first build
    vercel.deploy(project, REPO, "abc", lambda: FILES)
    assert vercel.project(REPO)["id"] == "prj_new"  # and after it
    assert len(cloud.made("POST", "/v11/projects")) == 1


def test_a_project_with_our_name_that_is_something_else_is_left_alone(cloud, vercel):
    cloud.vercel[0]["link"] = None  # it has a site, and this command did not build that
    with pytest.raises(OwnerNeeded, match="vercel_project"):
        vercel.project(REPO)
    cloud.vercel[0]["link"] = {"type": "github", "org": "owner", "repo": "other", "repoId": 8}
    cloud.deployments.clear()
    with pytest.raises(OwnerNeeded, match="vercel_project"):
        vercel.project(REPO)
    assert vercel.project(REPO, "humanizer")["id"] == "prj_1"  # the owner says that it is the one
    assert not cloud.made("POST", "/v11/projects") and not cloud.made("PATCH")


def test_the_site_is_built_from_the_web_folder(cloud, vercel):
    cloud.vercel[0]["rootDirectory"] = None
    vercel.project(REPO)
    assert cloud.vercel[0]["rootDirectory"] == "web" and cloud.vercel[0]["framework"] == "nextjs"


def test_the_own_domain_wins_over_the_vercel_one(cloud, vercel):
    project = vercel.project(REPO)
    assert vercel.site(project) == "https://humanizer.vercel.app"
    cloud.domains.append({"name": "humanizer.example", "verified": True})
    cloud.domains.append({"name": "new.example", "verified": False})
    assert vercel.site(project) == "https://humanizer.example"
    assert vercel.site(project, "https://humanizer.vercel.app/") == "https://humanizer.vercel.app"
    with pytest.raises(OwnerNeeded, match="other.example"):
        vercel.site(project, "https://other.example")


def test_the_keys_go_to_production_only_and_the_secret_one_is_sensitive(cloud, vercel):
    project = vercel.project(REPO)
    vercel.set_env(project, ENV, secret=["SUPABASE_SECRET_KEY"])
    assert {e["key"]: (e["type"], e["target"]) for e in cloud.env} == {
        "NEXT_PUBLIC_SUPABASE_URL": ("plain", ["production"]), "SUPABASE_SECRET_KEY": ("sensitive", ["production"])}
    # A second time: the plain one is the same, the secret one can't be read back, so it is written again.
    cloud.calls.clear()
    vercel.set_env(project, ENV, secret=["SUPABASE_SECRET_KEY"])
    assert cloud.made("POST", "/env") == [] and cloud.made("PATCH", "/env/") == [{"value": "sb_secret_x"}]


def test_keys_that_were_set_by_hand_become_keys_of_the_live_site_only(cloud, vercel):
    """A preview builds the code of a branch, also a new package from Dependabot, so it gets no key."""
    project, url = vercel.project(REPO), ENV["NEXT_PUBLIC_SUPABASE_URL"]
    cloud.env = [{"id": "env_0", "key": "NEXT_PUBLIC_SUPABASE_URL", "type": "plain", "value": url,
                  "target": ["production", "preview", "development"]},
                 {"id": "env_1", "key": "SUPABASE_SECRET_KEY", "type": "encrypted", "value": "old", "target": ["preview", "production"]}]
    vercel.set_env(project, ENV, secret=["SUPABASE_SECRET_KEY"])
    assert {e["key"]: (e["value"], e["target"]) for e in cloud.env} == {k: (v, ["production"]) for k, v in ENV.items()}
    cloud.calls.clear()
    vercel.set_env(project, ENV, secret=["SUPABASE_SECRET_KEY"])
    assert cloud.made("PATCH", "/env/") == [{"value": "sb_secret_x"}]


def test_a_refused_key_is_an_error(cloud, vercel):
    project = vercel.project(REPO)
    cloud.trouble["POST /v10/projects/prj_1/env"] = [(201, {"created": [], "failed": [{"error": {"code": "BAD", "message": "no", "key": "NEXT_PUBLIC_SUPABASE_URL"}}]})]
    with pytest.raises(CloudError, match="NEXT_PUBLIC_SUPABASE_URL"):
        vercel.set_env(project, ENV)


def test_a_deploy_builds_main_and_waits(cloud, vercel):
    project = vercel.project(REPO)
    assert vercel.live_commit(project) == "old"
    vercel.deploy(project, REPO, "new", lambda: pytest.fail("Vercel reads a linked repo itself"))
    [body] = cloud.made("POST", "/v13/deployments")
    assert body == {"name": "humanizer", "project": "prj_1", "target": "production",
                    "gitSource": {"type": "github", "repoId": 7, "ref": "main"}}
    assert vercel.live_commit(project) == "new"


def test_without_a_link_the_files_of_the_commit_are_sent(cloud, vercel):
    cloud.vercel.clear()
    project = vercel.project(REPO)
    vercel.deploy(project, REPO, "abc", lambda: FILES)
    [body] = cloud.made("POST", "/v13/deployments")
    assert {f["file"]: cloud.files[f["sha"]] for f in body.pop("files")} == FILES
    assert body == {"name": "humanizer", "project": "prj_new", "target": "production",
                    "projectSettings": {"framework": "nextjs", "rootDirectory": "web"},
                    "meta": {"humanizerRepo": REPO, "humanizerCommit": "abc"}}
    assert vercel.live_commit(project) == "abc"


def test_a_lost_upload_is_sent_again(cloud, vercel):
    cloud.vercel.clear()
    project = vercel.project(REPO)
    cloud.trouble["POST /v2/files"] = [(None, None), (500, {"error": {"message": "later"}})]
    vercel.deploy(project, REPO, "abc", lambda: FILES)
    assert set(cloud.files) == {hashlib.sha1(data).hexdigest() for data in FILES.values()}
    assert len(cloud.made("POST", "/v2/files")) == len(FILES) + 2


def test_the_live_commit_is_found_in_either_place(cloud, vercel):
    """Vercel's own description names two places for it."""
    project = vercel.project(REPO)
    cloud.deployments[-1].update(meta={}, gitSource={"type": "github", "sha": "abc"})
    assert vercel.live_commit(project) == "abc"
    cloud.deployments.clear()
    assert vercel.live_commit(project) is None


def test_a_failed_build_names_the_page_with_its_log(cloud, vercel):
    cloud.build = ["BUILDING", "ERROR"]
    with pytest.raises(CloudError, match="npm run build exited with 1.*https://vercel.com/x/humanizer/2"):
        vercel.deploy(vercel.project(REPO), REPO, "new", dict)


def test_a_build_that_never_ends_is_given_up(cloud, vercel):
    cloud.build = ["QUEUED"]
    with pytest.raises(CloudError, match="still QUEUED"):
        vercel.deploy(vercel.project(REPO), REPO, "new", dict, wait=0.1)


def test_every_team_call_names_the_team(cloud, vercel):
    project = vercel.project(REPO)
    vercel.set_env(project, ENV)
    vercel.site(project)
    vercel.deploy(project, REPO, "new", dict)
    vercel.deploy({**project, "link": None}, REPO, "new", lambda: FILES)
    later = [q for _, path, q, _ in cloud.calls if "prj_1" in path or "deployments" in path or "files" in path]
    assert later and all(q.get("teamId") == "team_1" for q in later)


# --- Google and Anthropic ---

def ask_google(cloud, client=CLIENT, secret="GOCSPX-right"):
    google_client(client, secret, CALLBACK, (f"{cloud.url}/o/oauth2/v2/auth", f"{cloud.url}/token"))


def test_a_right_google_client_passes(cloud):
    ask_google(cloud)
    assert [c[:2] for c in cloud.calls] == [("GET", "/o/oauth2/v2/auth"), ("POST", "/token")]


def test_a_wrong_google_client_is_seen_before_a_customer_sees_it(cloud):
    """Each of these would show every customer an error page of Google."""
    with pytest.raises(OwnerNeeded, match="google_client_id.*invalid_client"):
        ask_google(cloud, client="99-other.apps.googleusercontent.com")
    with pytest.raises(OwnerNeeded, match="google_client_secret") as err:
        ask_google(cloud, secret="GOCSPX-wrong")
    assert "GOCSPX" not in str(err.value)
    cloud.callbacks.clear()
    with pytest.raises(OwnerNeeded, match=f"redirect.*{CALLBACK}"):
        ask_google(cloud)


def test_google_that_does_not_answer_is_not_the_owners_fault(cloud):
    with pytest.raises(CloudError, match="Google did not answer"):
        google_client(CLIENT, "GOCSPX-right", CALLBACK, ("http://127.0.0.1:9/", "http://127.0.0.1:9/"))


def test_an_anthropic_key_is_tried_on_the_model_without_a_cost(cloud):
    Anthropic("sk-ant-right", cloud.url, pause=0).model("claude-opus-5-6")
    assert [c[:2] for c in cloud.calls] == [("GET", "/v1/models/claude-opus-5-6")]
    with pytest.raises(OwnerNeeded, match="anthropic_api_key.*platform.claude.com") as err:
        Anthropic("sk-ant-wrong", cloud.url, pause=0).model("claude-opus-5-6")
    assert "sk-ant-wrong" not in str(err.value)
    with pytest.raises(CloudError, match="claude-opus-9"):
        Anthropic("sk-ant-right", cloud.url, pause=0).model("claude-opus-9")


# --- All of them ---

def test_a_refused_token_says_which_one(cloud):
    with pytest.raises(OwnerNeeded, match="supabase_token") as err:
        Management("sbp_wrong", cloud.url, pause=0).project()
    assert "sbp_wrong" not in str(err.value)
    with pytest.raises(OwnerNeeded, match="vercel_token"):
        Vercel("vcp_wrong", cloud.url, pause=0).project(REPO)


def test_a_lost_answer_is_asked_for_again_but_nothing_is_made_twice(cloud, supabase, vercel):
    cloud.trouble["GET /v1/projects"] = [(None, None), (503, {"message": "try later"})]
    assert supabase.project()["ref"] == REF
    cloud.trouble["GET /v1/projects"] = [(None, None)] * 3
    with pytest.raises(CloudError, match="Supabase.*did not answer"):
        supabase.project()
    cloud.trouble["POST /v13/deployments"] = [(None, None)]
    with pytest.raises(CloudError, match="Vercel"):
        vercel.deploy(vercel.project(REPO), REPO, "new", dict)
    assert len(cloud.made("POST", "/v13/deployments")) == 1


def test_an_answer_that_is_not_json_is_said_plainly(cloud, supabase, monkeypatch):
    """A page of a Wi-Fi login, for example."""
    monkeypatch.setattr("worker.tests.fakecloud.json.dumps", lambda data: "<html>Log in to the Wi-Fi</html>")
    with pytest.raises(CloudError, match="Supabase: GET /v1/projects: the answer is not JSON"):
        supabase.project()


def test_no_token_and_no_key_in_an_error(cloud, supabase):
    cloud.trouble["GET /v1/projects"] = [(400, {"message": "bad header Bearer sbp_token and key sb_secret_" + "s" * 24})]
    with pytest.raises(CloudError) as err:
        supabase.project()
    assert "sbp_token" not in str(err.value) and "sssss" not in str(err.value)
    assert json.dumps(str(err.value))
