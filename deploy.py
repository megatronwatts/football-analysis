#!/usr/bin/env python3
"""One command to redeploy the site: `python deploy.py`

1. Vercel: production deploy of webapp/ in the personal scope below.
2. Render: redeploy of the API by calling a Render deploy hook.

The hook URL is a secret. It is read only from the RENDER_DEPLOY_HOOK environment variable, never stored in
this repo and never printed. If it is not set, Render is skipped with a message.

    python deploy.py                 # both
    python deploy.py --only vercel   # just the front end
    python deploy.py --only render   # just the API

Needs the Vercel CLI (`npm install -g vercel`) and `vercel login` done once. Uses only the standard library.
"""
import argparse
import os
import shutil
import subprocess
import sys
import urllib.error
import urllib.request

ROOT = os.path.dirname(os.path.abspath(__file__))
WEBAPP = os.path.join(ROOT, "webapp")
SCOPE = "richmondchidubem135gmailcoms-projects"  # personal (hobby) scope; never the team scopes
PROJECT = "football-analysis"


def run(cmd, cwd):
    # On Windows `vercel` is vercel.cmd; shutil.which finds the real file name.
    return subprocess.call(cmd, cwd=cwd)


def deploy_vercel():
    exe = shutil.which("vercel")
    if not exe:
        print("Vercel: the Vercel CLI is not installed. Run `npm install -g vercel`, then `vercel login`.")
        return False
    if not os.path.isdir(os.path.join(WEBAPP, ".vercel")):
        # Fresh clone: the link file (webapp/.vercel) is git-ignored, so link to the existing project first.
        print(f"Vercel: linking webapp/ to project {PROJECT} in scope {SCOPE} ...")
        if run([exe, "link", "--yes", "--project", PROJECT, "--scope", SCOPE], WEBAPP) != 0:
            print("Vercel: link failed (are you logged in? try `vercel login`).")
            return False
    print(f"Vercel: deploying webapp/ to production in scope {SCOPE} ...")
    if run([exe, "deploy", "--prod", "--yes", "--scope", SCOPE], WEBAPP) != 0:
        print("Vercel: deploy failed, see the output above.")
        return False
    print("Vercel: done.")
    return True


def deploy_render():
    hook = os.environ.get("RENDER_DEPLOY_HOOK", "").strip()
    if not hook:
        print("Render: SKIPPED. RENDER_DEPLOY_HOOK is not set. Get the hook URL in Render (your API service, "
              "Settings, Deploy Hook) and set it, e.g. PowerShell: $env:RENDER_DEPLOY_HOOK='<url>'. See DEPLOY.md.")
        return None
    print("Render: asking for a redeploy ...")
    try:
        req = urllib.request.Request(hook, method="POST", data=b"")
        with urllib.request.urlopen(req, timeout=30) as r:
            print(f"Render: redeploy requested (HTTP {r.status}). Watch progress in the Render dashboard.")
        return True
    except urllib.error.HTTPError as e:
        # Deliberately not printing the URL: it contains the secret key.
        print(f"Render: the hook answered HTTP {e.code}. Check that RENDER_DEPLOY_HOOK is the full, current URL.")
    except Exception as e:  # network error etc.
        print(f"Render: could not reach the hook ({type(e).__name__}).")
    return False


def main():
    ap = argparse.ArgumentParser(description="Deploy the front end (Vercel) and the API (Render).")
    ap.add_argument("--only", choices=["vercel", "render"], help="deploy just one of them")
    a = ap.parse_args()
    results = {}
    if a.only in (None, "vercel"):
        results["Vercel"] = deploy_vercel()
    if a.only in (None, "render"):
        results["Render"] = deploy_render()
    print("\nSummary: " + ", ".join(
        f"{k} {'ok' if v else 'SKIPPED' if v is None else 'FAILED'}" for k, v in results.items()))
    return 1 if any(v is False for v in results.values()) else 0


if __name__ == "__main__":
    sys.exit(main())
