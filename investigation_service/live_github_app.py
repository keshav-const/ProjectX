"""Opt-in real GitHub App verification. Read-only source, no execution.

Run only with an operator-provisioned dedicated App, private key file, and
approved installation/repository identity. Never log credentials or source.
"""
import argparse
import os
import sys
from pathlib import Path
import httpx
import jwt
from .github_intake import Grant
from .github_source import GitHubApiError,GitHubSourcePolicyError,GitHubSource,app_assertion,read_private_key
from .repo_index import build_index,search_index

REQUIRED={"contents","issues","pull_requests","metadata"}

class LiveCheckFailure(ValueError):
    """Only fixed stage labels and numeric HTTP status are safe to report."""
    def __init__(self,stage,status=None,policy=None):
        super().__init__(f"Live check failed at {stage}" +
                         (f" (GitHub HTTP {status})" if status is not None else "") +
                         (f" (policy: {policy})" if policy in GitHubSourcePolicyError.MESSAGES else ""))


def checked(stage,operation,report):
    try:
        result=operation()
    except (ValueError,KeyError,OSError,httpx.HTTPError,jwt.PyJWTError,TypeError,AttributeError) as exc:
        raise LiveCheckFailure(stage,
                               exc.status if isinstance(exc,GitHubApiError) else None,
                               exc.code if isinstance(exc,GitHubSourcePolicyError) else None) from None
    report(f"Live GitHub App stage passed: {stage}")
    return result


def verify_registration(source:GitHubSource,grant:Grant,*,require_events=False):
    assertion=app_assertion(source.app_id,source.private_key)
    app=source._request("GET","/app",assertion,limit=128*1024)
    install=source._request("GET",f"/app/installations/{grant.installation_id}",assertion,limit=128*1024)
    if (type(app.get("id")) is not int or install.get("app_id")!=app["id"]
            or install.get("id")!=grant.installation_id or install.get("suspended_at") is not None
            or install.get("repository_selection")!="selected"
            or install.get("account",{}).get("login","").lower()!=grant.repository.split("/")[0].lower()):
        raise ValueError("Installation is not the active, selected-repository App installation")
    for record in (app,install):
        permissions=record.get("permissions")
        if not isinstance(permissions,dict) or set(permissions)!=REQUIRED or any(v!="read" for v in permissions.values()):
            raise ValueError("App requires exactly contents/issues/pull_requests/metadata read permissions")
    if require_events and not {"issues","pull_request"}.issubset(set(app.get("events",[]))):
        raise ValueError("App must subscribe to issue and pull request events")
    return app["id"]

def verify_delivery(source,grant,delivery_id,webhook_url):
    from urllib.parse import urlparse
    parsed=urlparse(webhook_url)
    if (parsed.scheme!="https" or not parsed.hostname or parsed.username or parsed.password
            or parsed.path!="/api/github/webhook" or parsed.query or parsed.fragment):
        raise ValueError("Expected HTTPS ProjectX webhook ingress URL")
    assertion=app_assertion(source.app_id,source.private_key)
    config=source._request("GET","/app/hook/config",assertion,limit=65536)
    if (config.get("url")!=webhook_url or config.get("content_type")!="json"
            or str(config.get("insecure_ssl"))!="0"):
        raise ValueError("GitHub App webhook config does not match verified HTTPS ingress")
    delivery=source._request("GET",f"/app/hook/deliveries/{delivery_id}",assertion,limit=2*1024*1024)
    if (delivery.get("id")!=delivery_id or delivery.get("installation_id")!=grant.installation_id
            or delivery.get("repository_id")!=grant.repository_id
            or delivery.get("event") not in ("issues","pull_request")
            or delivery.get("action") not in ("opened","reopened","synchronize")
            or delivery.get("status_code")!=202):
        raise ValueError("Selected GitHub delivery is not an accepted issue/PR for this installation")
    # Verify the generic acknowledgement from our ingress, not merely any 2xx.
    import json
    payload=delivery.get("response",{}).get("payload")
    if isinstance(payload,str):
        payload=json.loads(payload)
    if payload!={"detail":"Delivery received."}:
        raise ValueError("GitHub delivery acknowledgement did not match ProjectX")
    return delivery_id

def run(source,grant,commit,delivery_id=None,webhook_url=None,*,report=lambda _:None):
    checked("app registration and installation",lambda:verify_registration(source,grant,require_events=delivery_id is not None),report)
    snapshot=checked("scoped pinned acquisition and token revocation",lambda:source.acquire(grant,commit),report)
    def index_check():
        if not snapshot.files:raise ValueError("Approved commit has no supported files")
        index=build_index(snapshot)
        symbols=[s["name"] for f in index["files"] for s in f["symbols"]]
        if not symbols or not search_index(index,symbols[0][:120]):
            raise ValueError("Live static index returned no searchable symbol")
        return symbols
    symbols=checked("static index and context search",index_check,report)
    result={"commit":snapshot.commit,"selected_files":len(snapshot.files),
            "skipped_supported_files":snapshot.skipped,"symbols":len(symbols),
            "installation_scope_verified":True,"installation_token_revoked":True,
            "webhook_delivery_verified":False}
    if delivery_id is not None:
        checked("hosted webhook delivery",lambda:verify_delivery(source,grant,delivery_id,webhook_url),report)
        result["webhook_delivery_verified"]=True
    return result

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repository",required=True)
    parser.add_argument("--repository-id",required=True,type=int)
    parser.add_argument("--installation-id",required=True,type=int)
    parser.add_argument("--commit",required=True)
    parser.add_argument("--delivery-id",type=int)
    parser.add_argument("--webhook-url")
    args=parser.parse_args()
    if args.delivery_id is not None and args.delivery_id<=0:parser.error("Positive delivery ID required")
    import json
    def report(message):
        print(message,file=sys.stderr,flush=True)
    def config():
        grant=Grant(args.installation_id,args.repository_id,args.repository,"live-static-smoke")
        key=read_private_key(Path(os.environ["PROJECTX_GITHUB_APP_PRIVATE_KEY"]))
        app_id=os.environ["PROJECTX_GITHUB_APP_ID"]
        app_assertion(app_id,key)
        return grant,key,app_id
    try:
        grant,key,app_id=checked("local key and configuration",config,report)
        with httpx.Client(timeout=10,follow_redirects=False,trust_env=False) as client:
            result=run(GitHubSource(client,app_id,key),grant,args.commit,args.delivery_id,args.webhook_url,report=report)
    except LiveCheckFailure as exc:
        parser.exit(1,str(exc)+"\n")
    print(json.dumps(result,sort_keys=True))

if __name__=="__main__":main()
